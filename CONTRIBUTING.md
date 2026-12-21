# Contributing to Phomemo PM-344 Virtual IPP Daemon

Thank you for your interest in contributing! This guide covers setting up your development environment, architecture conventions, and submitting pull requests.

## Development Setup

1. **Install system prerequisites**:
   - macOS: `brew install poppler uv`
   - Ubuntu/Debian: `sudo apt-get install -y poppler-utils` and install [`uv`](https://docs.astral.sh/uv/)
2. **Fork and clone the repository**:
   ```bash
   git clone https://github.com/<your-username>/phomemo-ipp-daemon.git
   cd phomemo-ipp-daemon
   ```
3. **Sync dependencies**:
   ```bash
   uv sync
   ```
4. **Create a local config (never committed)**:
   ```bash
   cp config.example.yaml config.yaml
   ```

## Running Tests

Run the full test suite with coverage via `uv`:

```bash
uv run pytest -v --cov=src
```

All tests must be written with `pytest` (do not introduce `unittest` suites) and must mock the socket/transport layer (`src.transport.send_to_printer` or `socket.socket`) so the test suite passes offline without physical printer hardware.

## Code & Architecture Conventions

- **Python Compatibility**: Maintain compatibility with Python 3.9+.
- **Configuration**: Define and validate all configuration options using Pydantic models in [`src/config.py`](src/config.py). Keep [`config.example.yaml`](config.example.yaml) and [`README.md`](README.md) in sync when adding or changing keys.
- **Image Scaling & Monochrome Processing**: Route print jobs through `resize_and_fit()` and `convert_to_monochrome()` in [`src/tspl.py`](src/tspl.py) so aspect ratios are preserved and both `"floyd-steinberg"` and `"threshold"` modes are respected.
- **Printer Transport**: Send all raw TSPL payloads over TCP port `9100` using the retry/timeout handler in [`src/transport.py`](src/transport.py).
- **mDNS / Bonjour Advertising**: Keep AirPrint TXT records in [`src/main.py`](src/main.py) compliant (`URF` including `W8`, `SRGB24`, `DM1`, and `pdl` listing `application/pdf`, `image/png`, `image/jpeg`).

## Submitting a Pull Request

1. Create a feature or fix branch from `main`.
2. Add or update tests covering your changes and verify `uv run pytest -v --cov=src` passes.
3. Confirm no local IPs, personal file paths, or `config.yaml` changes are staged.
4. Open a pull request against `main` and complete the PR checklist.

## Code of Conduct

All contributors are expected to follow our [Code of Conduct](CODE_OF_CONDUCT.md).
