---
name: phomemo-ipp-management
description: >-
  Use this skill when managing the Phomemo PM-344 Virtual IPP Daemon on macOS
  including building, running tests, manual execution, launchd setup, and CUPS registration.
---

# Phomemo IPP Daemon Management Runbook

This runbook describes standard procedures for configuring, launching, and validating the Virtual IPP Daemon.

## Setup Environment

1. Install Poppler (required for PDF rasterization):
   `brew install poppler`
2. Sync python dependencies using `uv`:
   `uv sync`
3. Create local configuration from template and set `printer.ip`:
   `cp config.example.yaml config.yaml`

## Running Tests

Execute the automated test suite with coverage reporting:
`uv run pytest -v --cov=src`

## Running the Daemon Manually

Start the daemon in active console mode:
`uv run python -m src.main --config config.yaml`

## Registering the Printer Queue in CUPS

Add the virtual printer to macOS System Settings and CUPS:
`lpadmin -p Phomemo_PM344 -E -v ipp://localhost:8631/printers/Phomemo_PM344 -m everywhere`

To remove the printer queue if rebuilding:
`lpadmin -x Phomemo_PM344`

## macOS Launchd Daemon Setup

1. Copy the plist configuration to the user Agents directory:
   `cp com.local.phomemo-ipp.plist ~/Library/LaunchAgents/`
2. Edit `~/Library/LaunchAgents/com.local.phomemo-ipp.plist` and replace all `YOUR_USER` placeholders (`ProgramArguments`, `WorkingDirectory`, `StandardOutPath`, `StandardErrorPath`).
3. Load the daemon:
   `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.local.phomemo-ipp.plist`
4. Stop/Unload the daemon:
   `launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.local.phomemo-ipp.plist`
5. Inspect the logs in real-time:
   `tail -f ~/Library/Logs/phomemo-ipp.log`

## Programmatic Verification

Submit a programmatic test print job bypassing the macOS print dialog:
`uv run python verify_ipp.py`
