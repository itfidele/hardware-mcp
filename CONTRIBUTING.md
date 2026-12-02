# Contributing to HardwareMCP

Thanks for helping! Hardware plus AI agents is new territory, so safety and clarity come first.

## Setup
See [docs/01-dev-setup.md](docs/01-dev-setup.md). In short:
```bash
pip install -e ".[dev]" && pre-commit install && pytest && ruff check .
```

## Workflow
1. Pick an issue (look for `good first issue`) or a task box in `docs/0*.md`, and comment that you're on it.
2. Branch: `feat/mqtt-backend`, `fix/serial-timeout`.
3. Write the test first. Automated tests must not need hardware or network: use `MockDevice`, the `simulator` fixture or `httpx.MockTransport`.
4. Run `ruff format . && ruff check . && pytest`.
5. Open a PR describing *what* changed and *how you tested it*. For firmware changes, say which board you tested on.

## Rules
- Anything with a real-world effect goes through `enforce()` and the audit log. No exceptions.
- Default to `deny`. New features must never widen what an existing config allows.
- Secrets only via `*_env` config keys or environment variables.
- Keep secrets, private files, real hostnames, private LAN addresses and personal home-directory paths out of commits. The hooks and CI warn about email addresses by default. You can use a GitHub noreply address for privacy or enable [strict email checks](SECURITY.md#keeping-secrets-and-personal-data-out-of-the-repository).
- Firmware: actuators off at boot, and validate every write.
- Keep the wire protocol backwards compatible. Breaking changes need a `protocol` version bump and a discussion issue.

## Commit style
Conventional commits: `feat:`, `fix:`, `docs:`, `test:`, `firmware:`, `chore:`.

## Code of conduct
See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). In short: be kind, assume good intent, and keep feedback about the code.
