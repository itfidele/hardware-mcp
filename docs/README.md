# HardwareMCP developer docs

Work through these in order. Each guide has **Tasks** (checkboxes you can turn into GitHub issues) and a **Done when** section.

1. [00 · Architecture](00-architecture.md): how the pieces fit together, and why
2. [01 · Dev setup](01-dev-setup.md): clone, install, green tests, simulator
3. [02 · MCP server core](02-mcp-server.md): tools, adding backends, next server tasks
4. [03 · ESP32 firmware](03-esp32-firmware.md): flashing, wiring, adding channels
5. [04 · Permissions & audit](04-permissions.md): the policy language, approvals, logs
6. [05 · Home Assistant](05-home-assistant.md): tokens, entity mapping
7. [06 · Connect MCP clients](06-connect-clients.md): Claude Desktop, Claude Code, Inspector, HTTP
8. [07 · Release & launch](07-release.md): PyPI, firmware binaries, demo and launch plan

Reference: [PROTOCOL.md](PROTOCOL.md) · [TESTING.md](TESTING.md) · [ROADMAP.md](ROADMAP.md)

**Suggested order for the first week:** 01 → 03 (flash a real board) → 06 (Claude Desktop demo) → record the GIF. Everything else can be iterated in public.
