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

The public-safety scan warns about email addresses in tracked files and commit metadata, including author, committer, co-author and sign-off addresses. By default, email findings alone allow commits, pushes and releases to proceed. Use a GitHub noreply address if you prefer to keep your email private.

| Where | Checks | Effect |
|---|---|---|
| Local commit and push hooks | Secret scanning and public-safety checks after `pre-commit install` | Secrets, private files, personal home-directory paths and private LAN addresses block the operation. |
| GitHub Actions and releases | Public-safety checks on tracked files and commit metadata, plus secret scanning across Git history | Blocking findings fail the scan and prevent the release from publishing. |
| GitHub account and repository settings | Optional email privacy and secret push protection | GitHub can independently reject a push when one of these protections applies. |

This command enables strict email checks for one scan of the tracked files and all commits reachable from `HEAD`.

```bash
python scripts/check_public_safety.py --commits HEAD --strict-emails
```

For local hooks, set the environment variable `HARDWARE_MCP_STRICT_EMAILS=1`. For CI and releases, set the GitHub Actions repository variable `HARDWARE_MCP_STRICT_EMAILS` to `1`. Leave it unset for warnings.

## Supported versions

Security fixes go into the latest release only.

## Reporting a vulnerability
Email security@nexttek.io (or open a private GitHub security advisory) with steps to reproduce. Please don't open a public issue for vulnerabilities. We aim to respond within 72 hours.
