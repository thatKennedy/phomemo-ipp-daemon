import logging
import io
from typing import List
from pdf2image import convert_from_bytes
from PIL import Image

def resize_and_fit(img: Image.Image, config) -> Image.Image:
    """
    Fits incoming image/page inside the printable label size, preserving aspect ratio.
    Adds white background padding to center the image.
    """
    target_w = int(config.label_size[0] * config.dpi)
    target_h = int(config.label_size[1] * config.dpi)
    
    img_w, img_h = img.size
    aspect_ratio = img_w / img_h
    target_aspect = target_w / target_h
    
    if img_w == target_w and img_h == target_h:
        return img
        
    if aspect_ratio > target_aspect:
        # Image is wider than target aspect ratio -> scale by width
        new_w = target_w
        new_h = int(target_w / aspect_ratio)
    else:
        # Image is taller than target aspect ratio -> scale by height
        new_h = target_h
        new_w = int(target_h * aspect_ratio)
        
    try:
        resample_filter = Image.Resampling.LANCZOS
    except AttributeError:
        resample_filter = Image.LANCZOS
        
    scaled_img = img.resize((new_w, new_h), resample=resample_filter)
    
    # Create white background canvas
    back = Image.new("RGB", (target_w, target_h), (255, 255, 255))
    
    # Paste centered
    offset_x = (target_w - new_w) // 2
    offset_y = (target_h - new_h) // 2
    back.paste(scaled_img, (offset_x, offset_y))
    
    return back

def convert_to_monochrome(img: Image.Image, dither_mode: str) -> Image.Image:
    """
    Converts image to 1-bit monochrome (dithered or standard thresholded).
    """
    if img.mode != "L":
        img = img.convert("L")
        
    if dither_mode == "threshold":
        # Pixels > 127 are white (1), <= 127 are black (0)
        return img.point(lambda p: 255 if p > 127 else 0).convert("1")
    else:
        # Floyd-Steinberg dithering
        return img.convert("1")

def process_document_bytes(
    payload: bytes,
    format_mime: str,
    config,
    dither_mode: str = "floyd-steinberg",
    copies: int = 1,
) -> bytes:
    """
    Ingests raw PDF or Image bytes, scales each page to fit the printable area,
    converts to 1-bit monochrome, and generates a TSPL byte block.
    """
    if not isinstance(copies, int) or isinstance(copies, bool) or copies < 1:
        raise ValueError(f"copies must be an integer >= 1, got {copies!r}")

    images = []
    
    # Check format based on MIME or magic bytes
    is_pdf = False
    if "pdf" in format_mime.lower():
        is_pdf = True
    elif payload.startswith(b"%PDF"):
        is_pdf = True
        
    if is_pdf:
        logging.info("Processing PDF document for TSPL conversion")
        images = convert_from_bytes(payload, dpi=config.dpi)
        if not images:
            raise ValueError("Could not rasterize PDF payload.")
    else:
        logging.info("Processing image document for TSPL conversion")
        try:
            img = Image.open(io.BytesIO(payload))
            images = [img]
        except Exception as e:
            raise ValueError(f"Could not parse payload as image: {e}")

    tspl = bytearray()
    tspl.extend(f"SIZE {config.label_size[0]},{config.label_size[1]}\n".encode("ascii"))
    tspl.extend(f"GAP {config.gap[0]},{config.gap[1]}\n".encode("ascii"))

    if len(images) == 1:
        img = images[0]
        logging.info(f"Processing document page 1/1: size={img.size}, copies={copies}")
        fitted_img = resize_and_fit(img, config)
        mono_img = convert_to_monochrome(fitted_img, dither_mode)

        width_px, height_px = mono_img.size
        width_bytes = (width_px + 7) // 8

        tspl.extend(b"CLS\n")
        tspl.extend(f"BITMAP 0,0,{width_bytes},{height_px},0,".encode("ascii"))
        tspl.extend(mono_img.tobytes())
        tspl.extend(f"\nPRINT 1,{copies}\n".encode("ascii"))
    else:
        page_blocks: List[bytes] = []
        for i, img in enumerate(images):
            logging.info(
                f"Processing document page {i + 1}/{len(images)}: size={img.size}, copies={copies}"
            )
            fitted_img = resize_and_fit(img, config)
            mono_img = convert_to_monochrome(fitted_img, dither_mode)

            width_px, height_px = mono_img.size
            width_bytes = (width_px + 7) // 8

            page_block = bytearray()
            page_block.extend(b"CLS\n")
            page_block.extend(f"BITMAP 0,0,{width_bytes},{height_px},0,".encode("ascii"))
            page_block.extend(mono_img.tobytes())
            page_block.extend(b"\nPRINT 1,1\n")
            page_blocks.append(bytes(page_block))

        for _ in range(copies):
            for block in page_blocks:
                tspl.extend(block)

    return bytes(tspl)
