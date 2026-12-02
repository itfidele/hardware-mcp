# 4 · Permissions & audit

**Goal:** the human, not the agent, decides what hardware actions can happen, and every action is recorded.
**Status:** ✅ Implemented in `permissions.py`, `server.enforce()` and `audit.py`.

## Policy language

```yaml
policy:
  default: deny            # allow | confirm | deny. Applies when no rule matches. Keep it `deny`.
  rules:                   # evaluated top-to-bottom; FIRST match wins
    - action: read         # read | write | *          (default *)
      device: "*"          # wildcard on device name   (default *)
      channel: "*"         # wildcard on channel name  (default *)
      effect: allow        # allow | confirm | deny    (required)
```

Wildcards are shell-style and case-sensitive: `*`, `?`, `[ab]`. For example, `lock.*` matches every Home Assistant lock entity, and `relay?` matches `relay1` to `relay9`.

| Effect | What happens |
|---|---|
| `allow` | Runs immediately. Writes are audited. |
| `confirm` | The client shows the human an *Approve?* form (MCP elicitation). It runs only on an explicit approve. Decline, cancel or "approve: false" is refused and audited. |
| `deny` | Refused and audited. The device is never contacted. |

### Fail-closed behaviour

If the MCP client doesn't support elicitation, a `confirm` action **can't run**: the SDK rejects the call before the tool body. Check what your client supports in [06-connect-clients.md](06-connect-clients.md). If it lacks elicitation, use `allow` for low-risk channels and `deny` for everything else.

### Recommended pattern

```yaml
rules:
  - { action: read,  effect: allow }                         # reading is usually harmless
  - { action: write, channel: "lock*",   effect: deny }      # never let an agent unlock doors
  - { action: write, channel: "heater*", effect: deny }      # or anything that can start a fire
  - { action: write, channel: led,       effect: allow }     # harmless outputs
  - { action: write, effect: confirm }                       # everything else: ask me
```

**Put deny rules before broader allow or confirm rules.** Because the first match wins, a broad rule placed early shadows the specific ones after it.

The agent can call `get_policy` to see these rules, which avoids pointless denied calls.

## Audit log

```yaml
audit_log: ~/.hardware-mcp/audit.jsonl
```

There is one JSON object per line:

```json
{"ts":"2026-12-02T16:40:11+00:00","action":"write","device":"desk-esp32","channel":"relay1","value":"on","effect":"confirm","outcome":"ok","result":1}
{"ts":"2026-12-02T16:41:02+00:00","action":"write","device":"home","channel":"lock.front_door","effect":"deny","outcome":"denied","value":0}
```

`outcome` is one of `ok`, `denied`, `declined` or `error`. Allowed reads aren't logged (that would be too noisy); confirmed reads are.

```bash
tail -f ~/.hardware-mcp/audit.jsonl | jq .
jq 'select(.outcome=="denied")' ~/.hardware-mcp/audit.jsonl
```

## Tasks

- [ ] **4.1 Value constraints in rules**, such as `value_max: 50` for fan speed, or `values: [0]` (allow turning off, confirm turning on).
- [ ] **4.2 Time windows**, such as `hours: "08:00-20:00"`.
- [ ] **4.3 Rate limits per rule** (same as task 2.2).
- [ ] **4.4 `hardware-mcp policy test write desk relay1`**: a CLI command that prints which rule matched. This makes debugging policies easy.
- [ ] **4.5 Lint warnings for shadowed rules**: a rule that can never match because an earlier one covers it.
- [ ] **4.6 Audit log rotation.**

## How to test

```bash
pytest tests/test_permissions.py tests/test_server.py -v
```

Manually: set a channel to `confirm`, ask Claude to change it, then decline in the client. Check that the device didn't change and the audit log says `declined`.
