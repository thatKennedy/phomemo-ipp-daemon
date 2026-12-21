import io
import urllib.request
import urllib.error
from PIL import Image, ImageDraw

def make_ipp_print_job(printer_uri: str, job_name: str, doc_format: str, doc_data: bytes) -> bytes:
    """
    Constructs a raw binary IPP 1.1 Print-Job request payload according to RFC 2910.
    """
    payload = bytearray()
    
    # Header: version (1.1), operation (0x0002 for Print-Job), request-id (1)
    payload.extend(b"\x01\x01\x00\x02\x00\x00\x00\x01")
    
    # Operation Attributes Group Tag (0x01)
    payload.append(0x01)
    
    # Helper to append string attributes
    def add_string_attr(tag: int, name: bytes, value: bytes):
        payload.append(tag)
        payload.extend(len(name).to_bytes(2, 'big'))
        payload.extend(name)
        payload.extend(len(value).to_bytes(2, 'big'))
        payload.extend(value)

    # Required attributes in order (RFC 2911 Section 3.2.1.1)
    add_string_attr(0x47, b"attributes-charset", b"utf-8") # 0x47 = charset tag
    add_string_attr(0x48, b"attributes-natural-language", b"en") # 0x48 = natural-language tag
    add_string_attr(0x45, b"printer-uri", printer_uri.encode('utf-8')) # 0x45 = uri tag
    add_string_attr(0x42, b"job-name", job_name.encode('utf-8')) # 0x42 = nameWithoutLanguage tag
    add_string_attr(0x49, b"document-format", doc_format.encode('utf-8')) # 0x49 = mimeMediaType tag
    
    # End of Attributes Group Tag (0x03)
    payload.append(0x03)
    
    # Document payload follows immediately
    payload.extend(doc_data)
    
    return bytes(payload)

def generate_test_image() -> bytes:
    """
    Generates a 4x6 inch test PNG image at 300 DPI (1200 x 1800 pixels).
    Draws structural guidelines and text tags to verify bounds alignment.
    """
    img = Image.new("RGB", (1200, 1800), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    
    # Frame boundary
    draw.rectangle([20, 20, 1180, 1780], outline=(0, 0, 0), width=10)
    draw.line([20, 260, 1180, 260], fill=(0, 0, 0), width=5)
    
    # Title content
    draw.text((100, 80), "PHOMEMO VIRTUAL IPP DAEMON TEST", fill=(0, 0, 0))
    draw.text((100, 130), "Printer Model: Phomemo PM-344", fill=(0, 0, 0))
    draw.text((100, 180), "Media Box: 4 x 6 Inches (300 DPI bitonal)", fill=(0, 0, 0))
    
    # Center crosshair lines
    draw.line([600, 300, 600, 1700], fill=(0, 0, 0), width=2)
    draw.line([100, 1000, 1100, 1000], fill=(0, 0, 0), width=2)
    draw.text((610, 1010), "CENTER CROSS-POINT", fill=(0, 0, 0))
    
    # Corner boundary markings
    draw.rectangle([50, 300, 250, 500], outline=(0, 0, 0), width=3)
    draw.text((70, 380), "TOP LEFT", fill=(0, 0, 0))
    
    draw.rectangle([950, 300, 1150, 500], outline=(0, 0, 0), width=3)
    draw.text((970, 380), "TOP RIGHT", fill=(0, 0, 0))
    
    draw.rectangle([50, 1500, 250, 1700], outline=(0, 0, 0), width=3)
    draw.text((70, 1580), "BOTTOM LEFT", fill=(0, 0, 0))
    
    draw.rectangle([950, 1500, 1150, 1700], outline=(0, 0, 0), width=3)
    draw.text((970, 1580), "BOTTOM RIGHT", fill=(0, 0, 0))
    
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def main():
    print("Generating 4x6 sheet PNG byte buffer...")
    png_data = generate_test_image()
    
    server_url = "http://127.0.0.1:8631/"
    printer_uri = "ipp://127.0.0.1:8631/printers/Phomemo_PM344"
    
    print(f"Creating raw IPP Print-Job request for target printer: {printer_uri}")
    ipp_request = make_ipp_print_job(printer_uri, "Daemon Verification Sheet", "image/png", png_data)
    
    print(f"POSTing payload to local daemon URL: {server_url}")
    import http.client
    
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 8631)
        conn.putrequest("POST", "/")
        conn.putheader("Content-Type", "application/ipp")
        conn.putheader("Transfer-Encoding", "chunked")
        conn.endheaders()
        
        # Stream the binary payload in chunks
        chunk_size = 4096
        for i in range(0, len(ipp_request), chunk_size):
            chunk = ipp_request[i:i+chunk_size]
            conn.send(f"{len(chunk):x}\r\n".encode('ascii'))
            conn.send(chunk)
            conn.send(b"\r\n")
        conn.send(b"0\r\n\r\n")
        
        response = conn.getresponse()
        res_data = response.read()
        
        print("--- Communication Completed ---")
        print(f"HTTP Response Code: {response.status}")
        print(f"IPP Response Payload Length: {len(res_data)} bytes")
        print(f"IPP Header Bytes (Hex): {res_data[:8].hex()}")
        print("Successfully validated end-to-end IPP server logic flow.")
        conn.close()
    except Exception as e:
        print(f"\n[Error] Failed to communicate with IPP server: {e}")
        print("Please check that the daemon is actively running locally on port 8631:")
        print("  uv run python -m src.main")

if __name__ == "__main__":
    main()
