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

## Git & Pull Request Workflow

Use the GitHub CLI (`gh`) to structure, verify, and merge all pull requests into `main`:

- **Branching Strategy**: Never commit directly to `main`. Branch from an up-to-date `main` using a descriptive prefix (`feat/<topic>`, `fix/<topic>`, `docs/<topic>`, `chore/<topic>`).
- **Commit Structure**: Use Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`) with focused, logically cohesive commits. Keep unrelated changes out of the PR.
- **Pre-PR Verification & Privacy Hygiene**:
  - Run `uv run pytest -v --cov=src` locally before pushing (matching [`.github/workflows/ci.yml`](.github/workflows/ci.yml), which validates Python 3.9, 3.11, and 3.13 via `uv sync --locked`).
  - Inspect `git status` and `git diff` to confirm `config.yaml`, personal file paths, and local LAN IPs are never staged or committed.
- **Opening PRs (`gh pr create`)**:
  - Push the branch with upstream tracking (`git push -u origin <branch>`).
  - Create the PR targeting `main` with `gh pr create --base main`, following the structure and completed checklist in [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md) (`Summary`, `Related Issues`, `Testing`, and `Checklist`).
- **CI & Review Lifecycle (`gh pr checks` / `gh pr view`)**:
  - Monitor GitHub Actions checks via `gh pr checks --watch` and inspect any failure logs with `gh run view --log-failed`.
  - Resolve CI failures or review feedback on the feature branch before merging.
- **Merging & Local Sync (`gh pr merge`)**:
  - Merge into `main` only after all required CI matrix checks pass using `gh pr merge --squash --delete-branch` (or `--merge --delete-branch` when preserving multi-commit history is explicitly desired).
  - Switch back and fast-forward local `main` (`git checkout main && git pull --ff-only`) so local services and subsequent branches track the merged commit.
