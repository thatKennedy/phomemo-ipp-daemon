# Phomemo PM-344 Virtual IPP Daemon

[![CI](https://github.com/thatKennedy/phomemo-ipp-daemon/actions/workflows/ci.yml/badge.svg)](https://github.com/thatKennedy/phomemo-ipp-daemon/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A lightweight Virtual IPP (Internet Printing Protocol) & AirPrint server daemon in Python that exposes a network-connected **Phomemo PM-344** thermal label printer as a standard IPP Everywhere printer on macOS.

Print directly from the native macOS print dialog (`Cmd+P` in Chrome, Preview, Safari, Google Docs/Drawings, etc.) or programmatically from scripts—without proprietary printer drivers.

---

## Features

- **Driverless AirPrint / IPP Everywhere**: Advertises the printer via Bonjour/mDNS (`_ipp._tcp.local.`) and handles standard IPP 1.1 operations (`Get-Printer-Attributes`, `Print-Job`, `Create-Job`, `Send-Document`) with borderless 4"x6" media margins (`0 0 288 432`) to prevent edge clipping.
- **Native Multi-Copy Printing**: Supports IPP `copies` (`1..99`) from `lp -n <copies>` and macOS `Cmd+P` across both `Print-Job` and `Create-Job` + `Send-Document` flows—using hardware repeat (`PRINT 1,<copies>`) for single-page labels and collated output (`P1, P2, P1, P2`) for multi-page PDFs.
- **Multi-format & Multi-page Support**: Accepts `application/pdf`, `image/png`, and `image/jpeg`, rasterizing multi-page PDFs into sequential TSPL labels.
- **Aspect-Ratio Preserving Scaling**: Automatically scales and centers incoming pages onto a white label canvas to prevent distortion or clipping.
- **Configurable Monochrome Processing**: Switch between **Floyd-Steinberg dithering** (for images/gradients) and **binary thresholding** (for razor-sharp shipping barcodes and text).
- **Resilient TCP Transport**: Streams raw TSPL payloads to TCP port `9100` with configurable timeouts and automatic retry logic.
- **macOS Error Notifications**: Optional native macOS notifications when a print job fails.

---

## Architecture

```mermaid
flowchart LR
    A["macOS Apps / CUPS / Scripts<br/>(PDF, PNG, JPEG)"] -->|"IPP 1.1 (TCP :8631)<br/>+ Bonjour mDNS"| B["Virtual IPP Server<br/>(src/main.py & src/server.py)"]
    B --> C["Rasterizer & TSPL Encoder<br/>(Poppler + Pillow, src/tspl.py)"]
    C -->|"Raw TSPL BITMAP<br/>(TCP :9100 w/ retries)"| D["Phomemo PM-344<br/>Thermal Label Printer"]
```

---

## 1. Prerequisites

- **OS**: macOS (primary target; also runs on Linux, minus `launchd` and macOS notifications)
- **Python**: 3.9 or higher
- **Poppler** (required by `pdf2image` to rasterize PDFs):
  ```bash
  brew install poppler
  ```
- **[`uv`](https://docs.astral.sh/uv/)** (Python environment and dependency manager):
  ```bash
  brew install uv
  # or: curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
- **Network-reachable Phomemo PM-344**: Connect your printer to your local network (a static DHCP lease in your router is recommended) and confirm port `9100` is reachable:
  ```bash
  nc -zv <YOUR_PRINTER_IP> 9100
  ```

---

## 2. Installation & Quick Start

1. **Clone the repository**:
   ```bash
   git clone https://github.com/thatKennedy/phomemo-ipp-daemon.git
   cd phomemo-ipp-daemon
   ```

2. **Install dependencies with `uv`**:
   ```bash
   uv sync
   ```
   This creates a local `.venv` and installs all runtime and development dependencies.

3. **Create your local configuration**:
   ```bash
   cp config.example.yaml config.yaml
   ```
   Open `config.yaml` and set `printer.ip` to your Phomemo PM-344's local IP address. (`config.yaml` is gitignored so your local network settings stay private.)

---

## 3. Configuration Reference

Configuration is validated with Pydantic ([`src/config.py`](src/config.py)) and loaded from `config.yaml` (or any file passed via `--config`).

| Section | Key | Default | Description |
| :--- | :--- | :--- | :--- |
| `printer` | `ip` | `"192.168.1.100"` | Local IPv4 address of the Phomemo printer. |
| `printer` | `port` | `9100` | Raw TCP printing port (standard TSPL/JetDirect port). |
| `printer` | `timeout` | `5` | Socket connect/send timeout in seconds (3 attempts, 2s backoff). |
| `printer` | `dpi` | `300` | Print head resolution in DPI (PM-344 is `300`). |
| `printer` | `label_size` | `[4.0, 6.0]` | Label dimensions in inches as `[width, height]`. |
| `printer` | `gap` | `[0.12, 0.0]` | Label gap sensor setting in inches as `[gap_size, gap_offset]`. |
| `daemon` | `port` | `8631` | TCP port where the virtual IPP server listens. |
| `daemon` | `host` | `"0.0.0.0"` | Bind address. Use `"127.0.0.1"` for local-machine-only printing. |
| `daemon` | `dither_mode` | `"floyd-steinberg"` | `"floyd-steinberg"` for photos/graphics, or `"threshold"` for crisp barcodes and shipping labels. |
| `daemon` | `log_level` | `"INFO"` | Python log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |
| `daemon` | `enable_notifications` | `true` | Show macOS native notification banners on print errors. |

---

## 4. Running the Daemon

### Manual Execution (Foreground)

```bash
uv run python -m src.main --config config.yaml
```

### Background Service on macOS (`launchd`)

To start the daemon automatically on macOS login:

1. Copy the plist template into your user `LaunchAgents` directory:
   ```bash
   cp com.local.phomemo-ipp.plist ~/Library/LaunchAgents/
   ```
2. Open `~/Library/LaunchAgents/com.local.phomemo-ipp.plist` and replace **all four** occurrences of `YOUR_USER` (and adjust the repository path if you cloned outside `~/Developer`):
   - `ProgramArguments` (absolute path to `.venv/bin/python`)
   - `WorkingDirectory` (absolute path to your cloned repository)
   - `StandardOutPath` (log file path)
   - `StandardErrorPath` (log file path)
3. Load and start the service:
   ```bash
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.local.phomemo-ipp.plist
   ```
4. Tail the logs to verify startup:
   ```bash
   tail -f ~/Library/Logs/phomemo-ipp.log
   ```

To stop and unload the service:
```bash
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.local.phomemo-ipp.plist
```

---

## 5. Adding the Printer to macOS

Once the daemon is running, register the virtual printer using either method:

### Option A: Command Line (Fastest)

```bash
lpadmin -p Phomemo_PM344 -E -v ipp://localhost:8631/printers/Phomemo_PM344 -m everywhere
```

To remove the printer queue later:
```bash
lpadmin -x Phomemo_PM344
```

### Option B: macOS System Settings GUI

1. Open **System Settings > Printers & Scanners**.
2. Click **Add Printer, Scanner, or Fax...**.
3. Select **Phomemo_PM344** under the Bonjour list.
4. macOS will query its attributes via IPP Everywhere and add the printer automatically.

---

## 6. Verification & Automated Tests

### Programmatic Print Test

With the daemon running, send a 4x6" test calibration sheet directly over IPP without opening a print dialog:

```bash
uv run python verify_ipp.py
```

### Unit & Integration Test Suite

Run all offline tests (printer socket transport is mocked):

```bash
uv run pytest -v --cov=src
```

---

## 7. Hardware & Platform Compatibility

- **Tested Hardware**: Phomemo PM-344 (300 DPI, 4x6" thermal shipping labels over TCP port `9100`).
- **Other TSPL Printers**: Other network-enabled TSPL thermal label printers listening on raw TCP port `9100` may also work by adjusting `printer.dpi`, `printer.label_size`, and `printer.gap` in `config.yaml`.
- **Linux**: The core IPP server, Zeroconf/mDNS broadcaster, and TSPL converter work on Linux with `poppler-utils` installed (macOS `osascript` notifications are automatically skipped on non-Darwin hosts).

---

## 8. Troubleshooting

- **PDF print jobs fail under `launchd` with `PDFInfoNotInstalledError`**: Ensure Homebrew's bin directory (`/opt/homebrew/bin` on Apple Silicon or `/usr/local/bin` on Intel) is included in `EnvironmentVariables.PATH` inside your `~/Library/LaunchAgents/com.local.phomemo-ipp.plist`.
- **Printer connection timed out / refused**: Verify `printer.ip` in `config.yaml` matches your printer's current IP and test `nc -zv <printer-ip> 9100`. Assign a static DHCP reservation in your router so the IP doesn't change.
- **Barcodes look fuzzy or fail to scan**: Set `daemon.dither_mode: "threshold"` in `config.yaml` and restart the daemon.
- **Labels drift or misalign across multiple pages**: Adjust `printer.gap` (default `[0.12, 0.0]`) to match your label stock's physical gap spacing and run a gap calibration on the printer.
- **Stale CUPS queue**: Remove and re-register the queue:
  ```bash
  lpadmin -x Phomemo_PM344
  lpadmin -p Phomemo_PM344 -E -v ipp://localhost:8631/printers/Phomemo_PM344 -m everywhere
  ```

---

## 9. Security Note

By default, the daemon binds to `0.0.0.0:8631` without authentication so AirPrint/Bonjour discovery works across your local network. Run it only on trusted networks, or set `daemon.host: "127.0.0.1"` in `config.yaml` to restrict printing to the local machine. See [SECURITY.md](SECURITY.md) for more details.

---

## 10. Contributing & License

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and our [Code of Conduct](CODE_OF_CONDUCT.md) before opening a pull request.

This project is licensed under the [MIT License](LICENSE).
