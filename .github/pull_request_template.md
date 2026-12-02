## What changed

## How I tested it

- [ ] `pytest`, `ruff check .` and `ruff format --check .` pass
- [ ] Hardware: <!-- board or Home Assistant version, or "not hardware-related" -->

## Checklist

- [ ] Anything with a real-world effect goes through `enforce()` and the audit log
- [ ] Defaults still deny; no existing config allows more than before
- [ ] Checked for secrets, private files, real hostnames, private LAN addresses and personal home-directory paths. Email findings warn by default.
- [ ] Docs and `CHANGELOG.md` are updated
