import argparse
import logging
import sys
import time
import socket
import uuid
from ippserver.server import IPPServer, IPPRequestHandler
from zeroconf import Zeroconf, ServiceInfo

from .config import AppConfig
from .server import PhomemoPrinterBehaviour

def get_local_ip():
    """
    Retrieves the primary local network IP address of this machine.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Doesn't need to connect or be reachable, just triggers OS interface routing table lookup
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

def main():
    parser = argparse.ArgumentParser(description="Phomemo PM-344 Virtual IPP Daemon")
    parser.add_argument("-c", "--config", default="config.yaml", help="Path to config.yaml file")
    args = parser.parse_args()

    # Load configuration
    try:
        config = AppConfig.load(args.config)
    except Exception as e:
        print(f"Error loading configuration file {args.config}: {e}", file=sys.stderr)
        sys.exit(1)

    # Configure logging (redirect to stdout for launchd logging extraction)
    log_level_str = config.daemon.log_level.upper()
    log_level = getattr(logging, log_level_str, logging.INFO)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)]
    )
    logger = logging.getLogger("phomemo-ipp")
    logger.info("Initializing Phomemo Virtual IPP Daemon...")

    # Instantiate custom IPP behaviour
    behaviour = PhomemoPrinterBehaviour(config)
    
    local_ip = get_local_ip()
    logger.info(f"Using local IP: {local_ip}")
    
    # Configure behaviour URIs
    behaviour.base_uri = f"ipp://{local_ip}:{config.daemon.port}/".encode('utf-8')
    behaviour.printer_uri = f"ipp://{local_ip}:{config.daemon.port}/printers/Phomemo_PM344".encode('utf-8')

    # Create socket server
    server = IPPServer((config.daemon.host, config.daemon.port), IPPRequestHandler, behaviour)
    
    # Initialize Zeroconf Bonjour advertisement
    logger.info(f"Advertising IPP printer on local network (port {config.daemon.port})...")
    zc = Zeroconf()
    
    # AirPrint / IPP standard TXT keys
    desc = {
        "txtvers": "1",
        "qtotal": "1",
        "rp": "printers/Phomemo_PM344",
        "ty": "Phomemo PM-344",
        "note": "Virtual IPP Printer Daemon",
        "product": "(Phomemo PM-344)",
        "pdl": "application/pdf,image/png,image/jpeg,application/postscript",
        "Color": "F",
        "UUID": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"phomemo-pm344.{local_ip}")),
        "printer-type": "0x3",  # Monochrome, standard printer
        "URF": "W8,SRGB24,CP1,IS1-1,MT1-2-8-9-10-11,OB1,PQ4,RS300,V1.4,DM1"  # AirPrint keys
    }
    
    info = ServiceInfo(
        "_ipp._tcp.local.",
        "Phomemo_PM344._ipp._tcp.local.",
        addresses=[socket.inet_aton(local_ip)],
        port=config.daemon.port,
        properties=desc,
        server="Phomemo_PM344.local."
    )
    
    zc.register_service(info)
    logger.info(f"mDNS Service registered: Phomemo_PM344._ipp._tcp.local.")

    # Start IPP server loop in a background thread to allow main loop handling of shutdown signals
    import threading
    server_thread = threading.Thread(target=server.serve_forever)
    server_thread.daemon = True
    server_thread.start()
    logger.info(f"IPP Server listening on {config.daemon.host}:{config.daemon.port}")
    
    try:
        while True:
            time.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Termination signal received. Shutting down...")
    finally:
        logger.info("Unregistering Bonjour service...")
        zc.unregister_service(info)
        zc.close()
        logger.info("Stopping IPP server...")
        server.shutdown()
        logger.info("Daemon stopped clean.")

if __name__ == "__main__":
    main()
