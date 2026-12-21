# Security Policy

## Network Security Model

By default, `phomemo-ipp-daemon` binds to `0.0.0.0:8631` without authentication so macOS AirPrint / Bonjour discovery works seamlessly on your local network.

- **Recommended for trusted home/office LANs only.**
- If you only need to print from the host running the daemon (or are on an untrusted/public Wi-Fi network), set `daemon.host: "127.0.0.1"` in your local `config.yaml` and register the printer via `ipp://localhost:8631/printers/Phomemo_PM344`.
- Never expose TCP port `8631` or your printer's raw TSPL port `9100` to the public internet.

## Supported Versions

Security fixes are applied to the latest release on the `main` branch.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately via GitHub Private Vulnerability Reporting:
https://github.com/thatKennedy/phomemo-ipp-daemon/security/advisories/new

Include a clear description of the issue, reproduction steps, and potential impact. You can expect an initial response within a few days.
