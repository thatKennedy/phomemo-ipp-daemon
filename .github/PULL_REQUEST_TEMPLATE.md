## Summary
Briefly describe the changes in this pull request.

## Related Issues
Closes #

## Testing
Describe how you verified these changes (e.g., `uv run pytest -v --cov=src`, `verify_ipp.py`, physical print test).

## Checklist
- [ ] `uv run pytest -v --cov=src` passes locally
- [ ] Any new tests mock the printer socket/transport layer so they run offline
- [ ] Updated `README.md` and/or `config.example.yaml` if configuration or usage changed
- [ ] Verified no personal paths, local LAN IPs, or `config.yaml` are committed
