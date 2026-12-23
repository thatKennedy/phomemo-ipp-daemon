import io
import pytest
from PIL import Image
from src.config import PrinterConfig
from src.tspl import resize_and_fit, convert_to_monochrome, process_document_bytes

@pytest.fixture
def printer_config():
    return PrinterConfig(
        ip="127.0.0.1",
        port=9100,
        timeout=5,
        dpi=300,
        label_size=[4.0, 6.0],
        gap=[0.12, 0.0]
    )

def test_resize_and_fit_aspect_wider(printer_config):
    # Image aspect ratio > target aspect ratio (e.g., landscape 800x400)
    img = Image.new("RGB", (800, 400), (0, 0, 0))
    fitted = resize_and_fit(img, printer_config)
    # Expected size is 4x300 = 1200, 6x300 = 1800
    assert fitted.size == (1200, 1800)

def test_resize_and_fit_aspect_taller(printer_config):
    # Image aspect ratio < target aspect ratio (e.g., portrait 300x900)
    img = Image.new("RGB", (300, 900), (0, 0, 0))
    fitted = resize_and_fit(img, printer_config)
    assert fitted.size == (1200, 1800)

def test_convert_to_monochrome_threshold():
    # Light gray image should become white (255)
    img_light = Image.new("RGB", (10, 10), (200, 200, 200))
    mono_light = convert_to_monochrome(img_light, "threshold")
    assert mono_light.mode == "1"
    assert mono_light.getpixel((0, 0)) == 255

    # Dark gray image should become black (0)
    img_dark = Image.new("RGB", (10, 10), (50, 50, 50))
    mono_dark = convert_to_monochrome(img_dark, "threshold")
    assert mono_dark.getpixel((0, 0)) == 0

def test_convert_to_monochrome_dither():
    # Grayscale image converted to 1-bit dithered
    img = Image.new("RGB", (10, 10), (128, 128, 128))
    mono = convert_to_monochrome(img, "floyd-steinberg")
    assert mono.mode == "1"

def test_process_document_bytes_png(printer_config):
    # Create simple PNG bytes
    img = Image.new("RGB", (100, 100), (255, 255, 255))
    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")
    png_data = img_bytes.getvalue()

    tspl_data = process_document_bytes(png_data, "image/png", printer_config)
    assert tspl_data.startswith(b"SIZE 4")
    assert b"GAP 0.12,0" in tspl_data
    assert b"CLS\n" in tspl_data
    assert b"BITMAP 0,0," in tspl_data
    assert tspl_data.endswith(b"\nPRINT 1,1\n")


def test_process_document_bytes_pdf(printer_config):
    # Generate a valid in-memory PDF via Pillow and rasterize through Poppler/pdf2image
    img = Image.new("RGB", (200, 300), (255, 255, 255))
    pdf_bytes = io.BytesIO()
    img.save(pdf_bytes, format="PDF", resolution=300.0)
    pdf_data = pdf_bytes.getvalue()
    assert pdf_data.startswith(b"%PDF")

    tspl_data = process_document_bytes(pdf_data, "application/pdf", printer_config)
    assert tspl_data.startswith(b"SIZE 4.0,6.0\n")
    assert b"GAP 0.12,0.0\n" in tspl_data
    assert b"CLS\n" in tspl_data
    # 4x6 in at 300 DPI = 1200x1800 px -> 150 bytes per row
    assert b"BITMAP 0,0,150,1800,0," in tspl_data
    assert tspl_data.endswith(b"\nPRINT 1,1\n")


def test_process_document_bytes_pdf_magic_header(printer_config):
    # Detect PDF from %PDF magic bytes even when MIME is generic
    img = Image.new("RGB", (100, 150), (255, 255, 255))
    pdf_bytes = io.BytesIO()
    img.save(pdf_bytes, format="PDF", resolution=150.0)
    pdf_data = pdf_bytes.getvalue()

    tspl_data = process_document_bytes(
        pdf_data, "application/octet-stream", printer_config, dither_mode="threshold"
    )
    assert b"BITMAP 0,0,150,1800,0," in tspl_data
    assert tspl_data.endswith(b"\nPRINT 1,1\n")


def test_process_document_bytes_single_page_multiple_copies(printer_config):
    img = Image.new("RGB", (100, 100), (255, 255, 255))
    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")

    tspl_data = process_document_bytes(
        img_bytes.getvalue(), "image/png", printer_config, copies=3
    )
    assert tspl_data.count(b"CLS\n") == 1
    assert tspl_data.count(b"BITMAP 0,0,") == 1
    assert tspl_data.endswith(b"\nPRINT 1,3\n")


@pytest.mark.parametrize("bad_copies", [0, -1, False, True])
def test_process_document_bytes_invalid_copies_raises(printer_config, bad_copies):
    img = Image.new("RGB", (100, 100), (255, 255, 255))
    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")

    with pytest.raises(ValueError):
        process_document_bytes(
            img_bytes.getvalue(), "image/png", printer_config, copies=bad_copies
        )


def test_process_document_bytes_multipage_pdf_collated_copies(printer_config):
    # Create a 2-page PDF with visually distinct pages (P1 black, P2 white)
    page1 = Image.new("RGB", (200, 300), (0, 0, 0))
    page2 = Image.new("RGB", (200, 300), (255, 255, 255))
    pdf_bytes = io.BytesIO()
    page1.save(pdf_bytes, format="PDF", save_all=True, append_images=[page2], resolution=300.0)

    tspl_data = process_document_bytes(
        pdf_bytes.getvalue(), "application/pdf", printer_config, copies=2
    )
    parts = tspl_data.split(b"CLS\n")
    assert len(parts) == 5  # header + 4 collated page blocks (P1, P2, P1, P2)
    header, p1_a, p2_a, p1_b, p2_b = parts
    assert header.startswith(b"SIZE 4.0,6.0\n")
    assert b"GAP 0.12,0.0\n" in header
    assert p1_a != p2_a
    assert p1_a == p1_b
    assert p2_a == p2_b
    for block in (p1_a, p2_a, p1_b, p2_b):
        assert b"BITMAP 0,0,150,1800,0," in block
        assert block.endswith(b"\nPRINT 1,1\n")
