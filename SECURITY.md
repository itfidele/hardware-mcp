# Security & safety

HardwareMCP lets software agents cause **physical** effects. Treat its config like firewall rules.

## Threat model (v0.1)
- **Prompt injection**: an agent reading a malicious web page or email may try to call `write_channel`. Mitigations: default deny, `confirm` for anything meaningful, `deny` for dangerous channels, the audit log.
- **A looping or misbehaving agent** hammers actuators. A mitigation (rate limits) is planned; until then, use `confirm`.
- **The HTTP transport has no auth in v0.1.** Bind to `127.0.0.1` only. Never expose it to a LAN or the internet.
- **Serial access**: anyone with access to the USB port can control the board directly. HardwareMCP doesn't change that.

## Your responsibilities
- Never set door locks, garage doors, heaters, stoves, chargers or anything that could cause injury or fire to `allow`. Use `deny`.
- Don't switch mains voltage with hobby relay modules unless you're qualified and the installation is enclosed and fused.
- Use the Home Assistant `entities:` allowlist.
- Keep tokens in environment variables, not YAML.

## Keeping secrets and personal data out of the repository

Everything pushed to a public repository is public for good: every file in every commit, and every commit's author email. Three layers stop leaks:

| Where | Checks | Effect |
|---|---|---|
| Your machine, on `git commit` and `git push` (after `pre-commit install`) | gitleaks for secrets; `scripts/check_public_safety.py` for emails, home-directory paths, LAN addresses, private files and commit emails | blocks before anything leaves your machine |
| GitHub Actions, on every push and pull request (`public-safety.yml`) | the same checks, over the full history | catches anything that got past the hooks, such as `git push --no-verify` |
| GitHub settings | email privacy with "Block command line pushes that expose my email"; secret scanning with push protection | blocks at the server |

Releases are only published if the scan passes. To check the whole history at any time:

```bash
python scripts/check_public_safety.py --commits HEAD
```

## Supported versions

Security fixes go into the latest release only.

## Reporting a vulnerability
Email security@nexttek.io (or open a private GitHub security advisory) with steps to reproduce. Please don't open a public issue for vulnerabilities. We aim to respond within 72 hours.
