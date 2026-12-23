import io
import struct
import pytest
from unittest.mock import patch, MagicMock
from PIL import Image
from ippserver.request import IppRequest
from ippserver.constants import (
    JobStateEnum,
    OperationEnum,
    SectionEnum,
    StatusCodeEnum,
    TagEnum,
)
from ippserver.parsers import Boolean, Integer
from src.config import AppConfig
from src.server import (
    OP_CREATE_JOB,
    OP_GET_PRINTER_ATTRIBUTES,
    OP_PRINT_JOB,
    OP_SEND_DOCUMENT,
    PhomemoPrinterBehaviour,
)

@pytest.fixture
def app_config():
    config = AppConfig()
    config.printer.ip = "127.0.0.1"
    config.printer.port = 9100
    config.printer.timeout = 5
    return config

@patch("src.server.send_to_printer")
def test_ipp_print_job_flow(mock_send, app_config):
    # Instantiate behaviour
    behaviour = PhomemoPrinterBehaviour(app_config)
    
    # 1. Create a dummy PNG image payload
    img = Image.new("RGB", (100, 100), (255, 255, 255))
    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")
    png_data = img_bytes.getvalue()

    # 2. Build mock IppRequest
    req = MagicMock(spec=IppRequest)
    req.version = (1, 1)
    req.opid_or_status = OperationEnum.print_job
    req.request_id = 12345
    
    # Mock only method
    def mock_only(section, name, tag):
        if name == b'document-format':
            return b'image/png'
        return None
    req.only.side_effect = mock_only

    # 3. Call behaviour.handle_ipp with document stream
    doc_stream = io.BytesIO(png_data)
    response = behaviour.handle_ipp(req, doc_stream)
    
    # Verify response structure
    assert response.version == (1, 1)
    
    # Verify transport call
    mock_send.assert_called_once()
    tspl_payload = mock_send.call_args[0][0]
    
    # Check headers and command boundaries in the payload
    assert tspl_payload.startswith(b"SIZE 4")
    assert b"GAP 0.12,0" in tspl_payload
    assert b"CLS\n" in tspl_payload
    assert b"BITMAP 0,0," in tspl_payload
    assert tspl_payload.endswith(b"\nPRINT 1,1\n")


def test_ipp_get_printer_attributes(app_config):
    behaviour = PhomemoPrinterBehaviour(app_config)

    req = MagicMock(spec=IppRequest)
    req.version = (1, 1)
    req.opid_or_status = OP_GET_PRINTER_ATTRIBUTES
    req.request_id = 42

    response = behaviour.handle_ipp(req, io.BytesIO(b""))
    assert response.opid_or_status == StatusCodeEnum.ok

    attrs = response._attributes
    assert attrs[(SectionEnum.printer, b"printer-name", TagEnum.name_without_language)] == [b"Phomemo_PM344"]
    assert attrs[(SectionEnum.printer, b"printer-make-and-model", TagEnum.text_without_language)] == [b"Phomemo PM-344"]
    assert attrs[(SectionEnum.printer, b"media-default", TagEnum.keyword)] == [b"oe_4x6_4x6in"]
    assert attrs[(SectionEnum.printer, b"color-supported", TagEnum.boolean)] == [Boolean(False).bytes()]

    supported_formats = attrs[(SectionEnum.printer, b"document-format-supported", TagEnum.mime_media_type)]
    assert b"application/pdf" in supported_formats
    assert b"image/png" in supported_formats
    assert b"image/jpeg" in supported_formats

    # Native copy support attributes
    assert attrs[(SectionEnum.printer, b"copies-default", TagEnum.integer)] == [Integer(1).bytes()]
    assert attrs[(SectionEnum.printer, b"copies-supported", TagEnum.range_of_integer)] == [
        struct.pack(">ii", 1, 99)
    ]

    # Zero hardware margins (hundredths of a mm) for borderless 4x6 PPD generation
    for margin_attr in (
        b"media-bottom-margin-supported",
        b"media-left-margin-supported",
        b"media-right-margin-supported",
        b"media-top-margin-supported",
    ):
        assert attrs[(SectionEnum.printer, margin_attr, TagEnum.integer)] == [Integer(0).bytes()]

    # Verify wire serialization round-trip preserves range_of_integer and margin integers
    parsed = IppRequest.from_string(response.to_string())
    assert struct.unpack(
        ">ii",
        parsed.only(SectionEnum.printer, b"copies-supported", TagEnum.range_of_integer),
    ) == (1, 99)
    assert Integer.from_bytes(
        parsed.only(SectionEnum.printer, b"copies-default", TagEnum.integer)
    ).integer == 1
    assert Integer.from_bytes(
        parsed.only(SectionEnum.printer, b"media-left-margin-supported", TagEnum.integer)
    ).integer == 0


@patch("src.server.send_to_printer")
def test_ipp_create_job_and_send_document_flow(mock_send, app_config):
    behaviour = PhomemoPrinterBehaviour(app_config)

    # Verify page data expectations for each operation type
    for opid, expected in [
        (OP_PRINT_JOB, True),
        (OP_SEND_DOCUMENT, True),
        (OP_CREATE_JOB, False),
        (OP_GET_PRINTER_ATTRIBUTES, False),
    ]:
        probe = MagicMock(spec=IppRequest)
        probe.opid_or_status = opid
        assert behaviour.expect_page_data_follows(probe) is expected

    # Step 1: Create-Job
    create_req = MagicMock(spec=IppRequest)
    create_req.version = (1, 1)
    create_req.opid_or_status = OP_CREATE_JOB
    create_req.request_id = 100

    create_resp = behaviour.handle_ipp(create_req, io.BytesIO(b""))
    assert create_resp.opid_or_status == StatusCodeEnum.ok
    job_id_bytes = create_resp._attributes[(SectionEnum.operation, b"job-id", TagEnum.integer)][0]
    job_id = Integer.from_bytes(job_id_bytes).integer
    assert job_id in behaviour.active_jobs
    assert behaviour.active_jobs[job_id]["state"] == JobStateEnum.pending
    mock_send.assert_not_called()

    # Step 2: Send-Document with PNG payload
    img = Image.new("RGB", (120, 180), (255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png_data = buf.getvalue()

    send_req = MagicMock(spec=IppRequest)
    send_req.version = (1, 1)
    send_req.opid_or_status = OP_SEND_DOCUMENT
    send_req.request_id = 101

    def mock_only(section, name, tag):
        if name == b"job-id":
            return Integer(job_id).bytes()
        if name == b"document-format":
            return b"image/png"
        return None

    send_req.only.side_effect = mock_only

    send_resp = behaviour.handle_ipp(send_req, io.BytesIO(png_data))
    assert send_resp.opid_or_status == StatusCodeEnum.ok
    assert behaviour.active_jobs[job_id]["state"] == JobStateEnum.completed
    mock_send.assert_called_once()
    tspl_payload = mock_send.call_args[0][0]
    assert tspl_payload.startswith(b"SIZE 4")
    assert b"BITMAP 0,0," in tspl_payload
    assert tspl_payload.endswith(b"\nPRINT 1,1\n")


def _make_png_bytes(color=(255, 255, 255), size=(100, 100)) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_two_page_pdf_bytes() -> bytes:
    page1 = Image.new("RGB", (200, 300), (0, 0, 0))
    page2 = Image.new("RGB", (200, 300), (255, 255, 255))
    buf = io.BytesIO()
    page1.save(buf, format="PDF", save_all=True, append_images=[page2], resolution=300.0)
    return buf.getvalue()


@patch("src.server.send_to_printer")
def test_ipp_print_job_with_copies(mock_send, app_config):
    behaviour = PhomemoPrinterBehaviour(app_config)

    req = MagicMock(spec=IppRequest)
    req.version = (1, 1)
    req.opid_or_status = OP_PRINT_JOB
    req.request_id = 200

    def mock_only(section, name, tag):
        if section == SectionEnum.operation and name == b"document-format":
            return b"image/png"
        if section == SectionEnum.job and name == b"copies" and tag == TagEnum.integer:
            return Integer(3).bytes()
        return None

    req.only.side_effect = mock_only

    response = behaviour.handle_ipp(req, io.BytesIO(_make_png_bytes()))
    assert response.opid_or_status == StatusCodeEnum.ok
    mock_send.assert_called_once()
    tspl_payload = mock_send.call_args[0][0]
    assert tspl_payload.count(b"BITMAP 0,0,") == 1
    assert tspl_payload.endswith(b"\nPRINT 1,3\n")


@patch("src.server.send_to_printer")
def test_ipp_create_job_copies_and_send_document(mock_send, app_config):
    behaviour = PhomemoPrinterBehaviour(app_config)

    # Step 1: Create-Job carries the Job Template 'copies' attribute
    create_req = MagicMock(spec=IppRequest)
    create_req.version = (1, 1)
    create_req.opid_or_status = OP_CREATE_JOB
    create_req.request_id = 300

    def create_only(section, name, tag):
        if section == SectionEnum.job and name == b"copies" and tag == TagEnum.integer:
            return Integer(2).bytes()
        return None

    create_req.only.side_effect = create_only

    create_resp = behaviour.handle_ipp(create_req, io.BytesIO(b""))
    assert create_resp.opid_or_status == StatusCodeEnum.ok
    job_id = Integer.from_bytes(
        create_resp._attributes[(SectionEnum.operation, b"job-id", TagEnum.integer)][0]
    ).integer

    # Step 2: Send-Document omits 'copies' (standard macOS CUPS flow)
    send_req = MagicMock(spec=IppRequest)
    send_req.version = (1, 1)
    send_req.opid_or_status = OP_SEND_DOCUMENT
    send_req.request_id = 301

    def send_only(section, name, tag):
        if section == SectionEnum.operation and name == b"job-id":
            return Integer(job_id).bytes()
        if section == SectionEnum.operation and name == b"document-format":
            return b"image/png"
        return None

    send_req.only.side_effect = send_only

    send_resp = behaviour.handle_ipp(send_req, io.BytesIO(_make_png_bytes()))
    assert send_resp.opid_or_status == StatusCodeEnum.ok
    mock_send.assert_called_once()
    tspl_payload = mock_send.call_args[0][0]
    assert tspl_payload.count(b"BITMAP 0,0,") == 1
    assert tspl_payload.endswith(b"\nPRINT 1,2\n")


@pytest.mark.parametrize("requested,expected", [(0, 1), (-5, 1), (150, 99)])
@patch("src.server.send_to_printer")
def test_ipp_copies_clamped_out_of_range(mock_send, app_config, requested, expected):
    behaviour = PhomemoPrinterBehaviour(app_config)

    req = MagicMock(spec=IppRequest)
    req.version = (1, 1)
    req.opid_or_status = OP_PRINT_JOB
    req.request_id = 400

    def mock_only(section, name, tag):
        if section == SectionEnum.operation and name == b"document-format":
            return b"image/png"
        if section == SectionEnum.job and name == b"copies" and tag == TagEnum.integer:
            return Integer(requested).bytes()
        return None

    req.only.side_effect = mock_only

    behaviour.handle_ipp(req, io.BytesIO(_make_png_bytes()))
    tspl_payload = mock_send.call_args[0][0]
    assert tspl_payload.endswith(f"\nPRINT 1,{expected}\n".encode("ascii"))


@patch("src.server.send_to_printer")
def test_ipp_print_job_missing_copies_does_not_inherit_cached_job(mock_send, app_config):
    behaviour = PhomemoPrinterBehaviour(app_config)

    # Simulate an existing cached Create-Job with job_id=1 and copies=5
    cached_req = MagicMock(spec=IppRequest)
    cached_req.only.side_effect = lambda s, n, t: (
        Integer(5).bytes() if (s == SectionEnum.job and n == b"copies" and t == TagEnum.integer) else None
    )
    behaviour.active_jobs[1] = {"state": JobStateEnum.completed, "attributes": cached_req}

    # Print-Job without copies should default to 1, not inherit job 1's copies
    req = MagicMock(spec=IppRequest)
    req.version = (1, 1)
    req.opid_or_status = OP_PRINT_JOB
    req.request_id = 500
    req.only.side_effect = lambda s, n, t: b"image/png" if n == b"document-format" else None

    behaviour.handle_ipp(req, io.BytesIO(_make_png_bytes()))
    tspl_payload = mock_send.call_args[0][0]
    assert tspl_payload.endswith(b"\nPRINT 1,1\n")


@patch("src.server.send_to_printer")
def test_ipp_create_job_multipage_pdf_collated_copies(mock_send, app_config):
    behaviour = PhomemoPrinterBehaviour(app_config)

    create_req = MagicMock(spec=IppRequest)
    create_req.version = (1, 1)
    create_req.opid_or_status = OP_CREATE_JOB
    create_req.request_id = 600
    create_req.only.side_effect = lambda s, n, t: (
        Integer(2).bytes() if (s == SectionEnum.job and n == b"copies" and t == TagEnum.integer) else None
    )

    create_resp = behaviour.handle_ipp(create_req, io.BytesIO(b""))
    job_id = Integer.from_bytes(
        create_resp._attributes[(SectionEnum.operation, b"job-id", TagEnum.integer)][0]
    ).integer

    send_req = MagicMock(spec=IppRequest)
    send_req.version = (1, 1)
    send_req.opid_or_status = OP_SEND_DOCUMENT
    send_req.request_id = 601

    def send_only(section, name, tag):
        if section == SectionEnum.operation and name == b"job-id":
            return Integer(job_id).bytes()
        if section == SectionEnum.operation and name == b"document-format":
            return b"application/pdf"
        return None

    send_req.only.side_effect = send_only

    behaviour.handle_ipp(send_req, io.BytesIO(_make_two_page_pdf_bytes()))
    mock_send.assert_called_once()
    tspl_payload = mock_send.call_args[0][0]

    # Split into header + 4 collated page blocks: P1, P2, P1, P2
    parts = tspl_payload.split(b"CLS\n")
    assert len(parts) == 5
    page_blocks = parts[1:]
    assert page_blocks[0] != page_blocks[1]
    assert page_blocks[0] == page_blocks[2]
    assert page_blocks[1] == page_blocks[3]
    for block in page_blocks:
        assert block.endswith(b"\nPRINT 1,1\n")
