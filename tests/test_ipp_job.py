import io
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
