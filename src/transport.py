import socket
import logging
import time

def send_to_printer(payload: bytes, config) -> bool:
    """
    Sends the raw TSPL payload to the physical printer via a TCP socket.
    Handles connection setup, timeout parameters, and transmission retries.
    """
    retries = 3
    delay = 2
    for attempt in range(1, retries + 1):
        try:
            logging.info(f"Connecting to printer at {config.ip}:{config.port} (Attempt {attempt}/{retries})")
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(config.timeout)
                s.connect((config.ip, config.port))
                s.sendall(payload)
                logging.info("Successfully sent payload to physical printer.")
                return True
        except (socket.timeout, socket.error) as e:
            logging.error(f"Socket connection or send failed on attempt {attempt}: {e}")
            if attempt < retries:
                logging.info(f"Retrying connection in {delay} seconds...")
                time.sleep(delay)
            else:
                logging.error("Failed to connect or print to physical printer after all retries.")
                raise e
    return False
