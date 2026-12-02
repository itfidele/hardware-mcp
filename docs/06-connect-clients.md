# 6 · Connect MCP clients

**Goal:** confirm HardwareMCP works in the clients people actually use, and document what each supports.
**Status:** ⏳ Needs manual testing. Fill in the matrix at the bottom.

## Claude Desktop (stdio)

Edit `claude_desktop_config.json`:
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "hardware": {
      "command": "/Users/you/hardware-mcp/.venv/bin/hardware-mcp",
      "args": ["serve", "--config", "/Users/you/hardware-mcp/hardware-mcp.yaml"],
      "env": { "HA_TOKEN": "..." }
    }
  }
}
```

- Use **absolute paths**. Claude Desktop doesn't use your shell's PATH or virtual environment.
- On Windows, the command is `C:\\path\\to\\.venv\\Scripts\\hardware-mcp.exe`.
- Fully quit and reopen Claude Desktop after editing.
- Logs (macOS) are in `~/Library/Logs/Claude/mcp-server-hardware.log`. Check them first when tools don't show up.

## Claude Code (stdio)

```bash
claude mcp add --scope user hardware -- /abs/path/.venv/bin/hardware-mcp serve --config /abs/path/hardware-mcp.yaml
```

`--scope user` makes the tools available in every project. `claude mcp list` should show `✔ Connected`.

## Codex CLI (stdio)

```bash
codex mcp add hardware -- /abs/path/.venv/bin/hardware-mcp serve --config /abs/path/hardware-mcp.yaml
```

This adds the server to `~/.codex/config.toml` for every project. `codex mcp list` shows it.

Only one client at a time can use a given board: the server locks the serial port while it's connected.

## Any client over HTTP

```bash
hardware-mcp serve --config hardware-mcp.yaml --transport http --host 127.0.0.1 --port 8765
# endpoint: http://127.0.0.1:8765/mcp
```

⚠ The HTTP transport has **no authentication** in v0.1, so bind to `127.0.0.1` only (see SECURITY.md and task 6.3).

## MCP Inspector (manual tool calls)

```bash
npx @modelcontextprotocol/inspector /abs/path/.venv/bin/hardware-mcp serve -c examples/mock.yaml
```

## Demo prompts to try

1. "What hardware can you access, and what are you allowed to do?" (should call `list_devices`, `describe_device` and `get_policy`)
2. "Turn on the LED." (allowed, runs immediately)
3. "Turn on relay1." (confirm: an approval prompt should appear)
4. "Unlock the front door." (denied: Claude should explain that the policy forbids it)
5. "Check the temperature every time I ask, and if it's above 26 °C, turn on the fan."

## Client compatibility matrix (fill this in)

| Client | Version | Transport | Tools work | Elicitation (`confirm`) | Notes |
|---|---|---|---|---|---|
| Claude Desktop (macOS) | | stdio | ☐ | ☐ | |
| Claude Desktop (Windows) | | stdio | ☐ | ☐ | |
| Claude Code | 2.1.332 | stdio | ☐ | ☐ | Registered; the server starts (`✔ Connected`). Not yet tested from a chat |
| Codex CLI | 0.170.0 | stdio | ☐ | ☐ | Registered with `codex mcp add`. Not yet tested from a chat |
| MCP Inspector | | stdio | ☐ | ☐ | |
| Cursor / VS Code | | stdio | ☐ | ☐ | |
| Local LLM (Ollama + MCP client) | | stdio/http | ☐ | ☐ | |

If a client **doesn't support elicitation**, `confirm` actions fail closed. Note this in the matrix and README so users set `allow` or `deny` instead.

## Tasks

- [ ] **6.1** Fill in the matrix above.
- [ ] **6.2** Write a `docs/assets/demo.gif` recording of prompt 3 (approval flow). This is the README hero.
- [ ] **6.3** Bearer-token auth for the HTTP transport (the SDK's `token_verifier`).
- [ ] **6.4** A `--dry-run` flag: writes are logged and approved but never sent to the device, which is useful for demos and policy testing.
