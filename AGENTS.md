# Phomemo IPP Daemon Project Rules

These guidelines are automatically applied when working on the `phomemo-ipp-daemon` codebase.

## Code Style & Architecture

- **Python Requirements**: Write standard Python compatible with version 3.9+.
- **Configuration Parsing**: Always use Pydantic models in [src/config.py](src/config.py) for validating and loading YAML settings. Do not load configuration keys ad-hoc.
- **Aspect Ratio Fitting**: All print jobs must run through `resize_and_fit()` in [src/tspl.py](src/tspl.py) to preserve image proportions, centering the content on a white background canvas.
- **Monochrome Processing**: Respect the configured `dither_mode` ("floyd-steinberg" or "threshold") when converting image sheets to 1-bit monochrome binary data.
- **Socket Communication**: All transmission of TSPL data to TCP port 9100 must use the robust retry and timeout logic implemented in [src/transport.py](src/transport.py).
- ** mDNS / Bonjour Advertising**: Keep the Zeroconf TXT records synchronized with standard AirPrint configurations. Ensure the `URF` key defines monochrome capability (`W8`, `SRGB24`, `DM1`) and the `pdl` list contains `application/pdf`, `image/png`, and `image/jpeg`.

## Test Requirements

- **Test Framework**: Always use `pytest`. Do not introduce `unittest` test suites.
- **Environment**: All testing and runs must be managed via `uv` (e.g., `uv run pytest`).
- **Mocking**: Always mock the socket transportation layer (`src.transport.send_to_printer` or the socket itself) in integration tests to allow off-network/offline builds to pass automatically.
