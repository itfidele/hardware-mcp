"""HardwareMCP wire protocol: newline-delimited JSON over serial or TCP.

Request:  {"id": 1, "op": "describe"}
          {"id": 2, "op": "read",  "channel": "temp"}
          {"id": 3, "op": "write", "channel": "relay1", "value": 1}
Response: {"id": 2, "ok": true, "value": 23.4}
          {"id": 3, "ok": false, "error": "unknown channel 'relay9'"}

See docs/PROTOCOL.md. The ESP32 firmware implements the device side in C++;
``handle_request`` below is the reference Python implementation used by the
simulator.
"""

from __future__ import annotations

import json
from typing import Any

from .devices.base import Device, DeviceError

PROTOCOL_VERSION = 1
OPS = {"describe", "read", "write", "ping"}


def encode(message: dict[str, Any]) -> bytes:
    return (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")


def decode(line: bytes | str) -> dict[str, Any] | None:
    """Parse one line. Returns None for blank or non-JSON lines (e.g. boot logs)."""
    if isinstance(line, bytes):
        line = line.decode("utf-8", errors="replace")
    line = line.strip()
    if not line.startswith("{"):
        return None
    try:
        msg = json.loads(line)
    except json.JSONDecodeError:
        return None
    return msg if isinstance(msg, dict) else None


def handle_request(device: Device, request: dict[str, Any]) -> dict[str, Any]:
    """Reference device-side handler (used by the simulator)."""
    rid = request.get("id")
    op = request.get("op")
    try:
        if op == "ping":
            return {"id": rid, "ok": True, "value": "pong", "protocol": PROTOCOL_VERSION}
        if op == "describe":
            return {
                "id": rid,
                "ok": True,
                "protocol": PROTOCOL_VERSION,
                "channels": [c.to_dict() for c in device.describe()],
            }
        if op == "read":
            return {"id": rid, "ok": True, "value": device.read(str(request.get("channel")))}
        if op == "write":
            if "value" not in request:
                raise DeviceError("write requires 'value'")
            value = device.write(str(request.get("channel")), request["value"])
            return {"id": rid, "ok": True, "value": value}
        raise DeviceError(f"unknown op {op!r}")
    except DeviceError as exc:
        return {"id": rid, "ok": False, "error": str(exc)}
