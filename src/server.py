import logging
import platform
import struct
import subprocess
from typing import Optional
from ippserver.behaviour import StatelessPrinter
from ippserver.constants import StatusCodeEnum, JobStateEnum, SectionEnum, TagEnum
from ippserver.request import IppRequest
from ippserver.parsers import Enum, Boolean, Integer
from ippserver.ppd import BasicPdfPPD
from .tspl import process_document_bytes
from .transport import send_to_printer

def send_macos_notification(title: str, message: str):
    """
    Sends a macOS native system notification using osascript.
    """
    if platform.system() == "Darwin":
        escaped_title = title.replace('\\', '\\\\').replace('"', '\\"')
        escaped_message = message.replace('\\', '\\\\').replace('"', '\\"')
        applescript = f'display notification "{escaped_message}" with title "{escaped_title}"'
        try:
            subprocess.run(["osascript", "-e", applescript], check=False)
        except Exception as notify_err:
            logging.warning(f"Could not send macOS notification: {notify_err}")

# IPP Operation ID Constants (RFC 2911 Section 4.4.15)
OP_PRINT_JOB = 0x0002
OP_VALIDATE_JOB = 0x0004
OP_CREATE_JOB = 0x0005
OP_SEND_DOCUMENT = 0x0006
OP_CANCEL_JOB = 0x0008
OP_GET_JOB_ATTRIBUTES = 0x0009
OP_GET_JOBS = 0x000a
OP_GET_PRINTER_ATTRIBUTES = 0x000b

# CUPS Extension Operation ID Constants
OP_CUPS_GET_DEFAULT = 0x4001
OP_CUPS_LIST_ALL_PRINTERS = 0x4002

# Supported copy range (RFC 2911 copies-supported)
MIN_COPIES = 1
MAX_COPIES = 99

class PhomemoPrinterBehaviour(StatelessPrinter):
    """
    Subclasses the StatelessPrinter behaviour from the ippserver package.
    Adds support for Print-Job, Create-Job, and Send-Document operations
    to expose standard compliant IPP attributes and pass document payloads to TSPL.
    """
    def __init__(self, config):
        self.config = config
        self.active_jobs = {}
        # We instantiate with BasicPdfPPD to instruct CUPS filter to process to PDF
        super().__init__(ppd=BasicPdfPPD())

    def expect_page_data_follows(self, ipp_request):
        """
        Overrides the expectation check. Document page data follows both the Print-Job
        and the Send-Document requests.
        """
        return ipp_request.opid_or_status in (OP_PRINT_JOB, OP_SEND_DOCUMENT)

    def get_handle_command_function(self, opid_or_status):
        """
        Routes the IPP request code to the appropriate response handler.
        """
        commands = {
            OP_GET_PRINTER_ATTRIBUTES: self.operation_printer_list_response,
            OP_CUPS_LIST_ALL_PRINTERS: self.operation_printer_list_response,
            OP_CUPS_GET_DEFAULT: self.operation_printer_list_response,
            OP_VALIDATE_JOB: self.operation_validate_job_response,
            OP_GET_JOBS: self.operation_get_jobs_response,
            OP_GET_JOB_ATTRIBUTES: self.operation_get_job_attributes_response,
            OP_PRINT_JOB: self.operation_print_job_response,
            OP_CREATE_JOB: self.operation_create_job_response,
            OP_SEND_DOCUMENT: self.operation_send_document_response,
            0x0d0a: self.operation_misidentified_as_http,
        }

        try:
            return commands[opid_or_status]
        except KeyError:
            logging.warning('Operation not supported 0x%04x', opid_or_status)
            return self.operation_not_implemented_response

    def operation_create_job_response(self, req, _psfile):
        """
        Handles Create-Job operation (0x0005). Prepares job metadata and returns job attributes.
        """
        job_id = self.create_job(req)
        self.active_jobs[job_id] = {
            'state': JobStateEnum.pending,
            'attributes': req
        }
        logging.info(f"Created IPP print job ID: {job_id}")
        attributes = self.print_job_attributes(
            job_id, JobStateEnum.pending,
            [b'job-incoming', b'job-data-insufficient']
        )
        return IppRequest(
            self.version,
            StatusCodeEnum.ok,
            req.request_id,
            attributes)

    def operation_send_document_response(self, req, psfile):
        """
        Handles Send-Document operation (0x0006). Reads page data and processes the print.
        """
        job_id = self._get_job_id_from_req(req)
        logging.info(f"Received Send-Document for job ID: {job_id}")
        
        attributes = self.print_job_attributes(
            job_id, JobStateEnum.processing,
            [b'none']
        )
        if psfile:
            self.handle_postscript(req, psfile)
        
        if job_id in self.active_jobs:
            self.active_jobs[job_id]['state'] = JobStateEnum.completed

        return IppRequest(
            self.version,
            StatusCodeEnum.ok,
            req.request_id,
            attributes)

    def _get_job_id_from_req(self, req):
        """
        Helper to pull the job ID from request operation attributes.
        """
        try:
            return Integer.from_bytes(
                req.only(
                    SectionEnum.operation,
                    b'job-id',
                    TagEnum.integer
                )
            ).integer
        except Exception:
            return 1

    def _extract_copies_from_request(self, req) -> Optional[int]:
        """
        Extracts the IPP Job Template 'copies' attribute from a request, if present.
        """
        if req is None:
            return None
        try:
            copies_bytes = req.only(
                SectionEnum.job,
                b'copies',
                TagEnum.integer
            )
            if copies_bytes is not None:
                return Integer.from_bytes(copies_bytes).integer
        except Exception:
            return None
        return None

    def _get_copies(self, ipp_request) -> int:
        """
        Resolves the requested copy count across both Print-Job and
        Create-Job + Send-Document flows. Defaults to 1 if omitted or
        unparseable, and clamps to [MIN_COPIES, MAX_COPIES].
        """
        copies = self._extract_copies_from_request(ipp_request)

        if copies is None and ipp_request.opid_or_status == OP_SEND_DOCUMENT:
            job_id = self._get_job_id_from_req(ipp_request)
            cached_job = self.active_jobs.get(job_id)
            if cached_job:
                copies = self._extract_copies_from_request(cached_job.get('attributes'))

        if copies is None:
            return MIN_COPIES

        clamped = max(MIN_COPIES, min(MAX_COPIES, copies))
        if clamped != copies:
            logging.warning(
                f"Requested copies ({copies}) outside supported range "
                f"[{MIN_COPIES}, {MAX_COPIES}]; clamped to {clamped}."
            )
        return clamped

    def handle_postscript(self, ipp_request, postscript_file):
        """
        Processes the incoming document bytes by converting them to TSPL and sending to the printer.
        """
        # Read the raw byte data from postscript_file
        data = bytearray()
        while True:
            block = postscript_file.read(4096)
            if not block:
                break
            data.extend(block)
            
        payload_bytes = bytes(data)
        logging.info(f"Ingested print document payload: {len(payload_bytes)} bytes")
        
        if len(payload_bytes) == 0:
            logging.warning("Empty print document payload received. Skipping.")
            return

        # Determine document format from IPP request
        format_mime = "application/pdf"
        try:
            format_mime_bytes = ipp_request.only(
                SectionEnum.operation,
                b'document-format',
                TagEnum.mime_media_type
            )
            if format_mime_bytes:
                format_mime = format_mime_bytes.decode('utf-8', errors='ignore')
        except Exception:
            pass

        copies = self._get_copies(ipp_request)
        logging.info(f"Document format detected/requested: {format_mime} (copies={copies})")

        try:
            # 1. Parse and rasterize the document into TSPL commands
            tspl_payload = process_document_bytes(
                payload_bytes, 
                format_mime, 
                self.config.printer,
                self.config.daemon.dither_mode,
                copies=copies,
            )
            # 2. Connect to printer and stream bytes
            send_to_printer(tspl_payload, self.config.printer)
            logging.info("Successfully sent print job to the Phomemo printer.")
        except Exception as e:
            logging.exception(f"Failed to process and print job: {e}")
            if getattr(self.config.daemon, 'enable_notifications', True):
                send_macos_notification("Phomemo Printer Error", f"Failed to print: {str(e)}")
            raise e

    def printer_list_attributes(self):
        """
        Overrides core printer list attributes to expose details matching
        user configuration for the Phomemo PM-344.
        """
        attr = super().printer_list_attributes()
        
        # Override fields as requested by the user
        attr[(SectionEnum.printer, b'printer-name', TagEnum.name_without_language)] = [b'Phomemo_PM344']
        attr[(SectionEnum.printer, b'printer-make-and-model', TagEnum.text_without_language)] = [b'Phomemo PM-344']
        attr[(SectionEnum.printer, b'printer-info', TagEnum.text_without_language)] = [b'Phomemo PM-344 Thermal Printer']
        
        # Expose supported document formats
        formats = [b'application/pdf', b'image/png', b'image/jpeg', b'application/postscript']
        attr[(SectionEnum.printer, b'document-format-supported', TagEnum.mime_media_type)] = formats
        attr[(SectionEnum.printer, b'document-format-default', TagEnum.mime_media_type)] = [b'application/pdf']
        
        # Advertise native multi-copy support (RFC 2911)
        attr[(SectionEnum.printer, b'copies-default', TagEnum.integer)] = [Integer(MIN_COPIES).bytes()]
        attr[(SectionEnum.printer, b'copies-supported', TagEnum.range_of_integer)] = [
            struct.pack(">ii", MIN_COPIES, MAX_COPIES)
        ]

        # Expose supported media sizes and zero hardware margins (hundredths of a mm)
        attr[(SectionEnum.printer, b'media-supported', TagEnum.keyword)] = [b'oe_4x6_4x6in', b'custom_min_4x6in']
        attr[(SectionEnum.printer, b'media-default', TagEnum.keyword)] = [b'oe_4x6_4x6in']
        attr[(SectionEnum.printer, b'media-bottom-margin-supported', TagEnum.integer)] = [Integer(0).bytes()]
        attr[(SectionEnum.printer, b'media-left-margin-supported', TagEnum.integer)] = [Integer(0).bytes()]
        attr[(SectionEnum.printer, b'media-right-margin-supported', TagEnum.integer)] = [Integer(0).bytes()]
        attr[(SectionEnum.printer, b'media-top-margin-supported', TagEnum.integer)] = [Integer(0).bytes()]
        
        # Color supported (monochrome only)
        attr[(SectionEnum.printer, b'color-supported', TagEnum.boolean)] = [Boolean(False).bytes()]
        
        return attr
