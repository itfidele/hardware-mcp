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

## Reporting a vulnerability
Email security@nexttek.io (or open a private GitHub security advisory) with steps to reproduce. Please don't open a public issue for vulnerabilities. We aim to respond within 72 hours.
