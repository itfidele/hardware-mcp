"""Command line: hardware-mcp serve | check | sim | init."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__

DEFAULT_CONFIG = os.environ.get("HARDWARE_MCP_CONFIG", "hardware-mcp.yaml")

STARTER_CONFIG = """\
# HardwareMCP config. See docs/04-permissions.md for the policy language.
audit_log: ./audit.jsonl

devices:
  # In-memory fake device: no hardware needed.
  - name: mock
    type: mock

  # Simulated ESP32: run `hardware-mcp sim` in another terminal first.
  # - name: sim-esp32
  #   type: serial
  #   url: socket://127.0.0.1:7777

  # Real ESP32 over USB (macOS: /dev/cu.usbserial-*, Linux: /dev/ttyUSB0, Windows: COM5)
  # - name: desk-esp32
  #   type: serial
  #   url: /dev/ttyUSB0
  #   baud: 115200

  # Home Assistant (token read from the HA_TOKEN environment variable)
  # - name: home
  #   type: homeassistant
  #   url: http://homeassistant.local:8123
  #   token_env: HA_TOKEN
  #   entities: [switch.desk_fan, sensor.office_temperature]

policy:
  default: deny
  rules:
    - { action: read,  device: "*",    channel: "*",      effect: allow }
    - { action: write, device: "*",    channel: "led",    effect: allow }
    - { action: write, device: "*",    channel: "lock*",  effect: deny }
    - { action: write, device: "*",    channel: "*",      effect: confirm }
"""


def _cmd_serve(args: argparse.Namespace) -> int:
    from .config import load_config
    from .server import create_server

    config = load_config(args.config)
    server = create_server(config)
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", host=args.host, port=args.port)
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    """Connect to every device and print its channels: the first thing to run."""
    from .config import load_config
    from .devices import DeviceError, build_devices

    config = load_config(args.config)
    devices = build_devices(config)
    ok = True
    for name, dev in devices.items():
        try:
            channels = dev.describe()
            print(f"[ok]   {name} ({dev.kind}): {len(channels)} channels")
            for c in channels:
                line = f"         - {c.name:<24} {c.kind:<8} {'rw' if c.writable else 'r '}"
                if c.unit:
                    line += f"  [{c.unit}]"
                if args.read and c.kind == "sensor":
                    try:
                        line += f"  = {json.dumps(dev.read(c.name))}"
                    except DeviceError as exc:
                        line += f"  ! {exc}"
                print(line)
        except DeviceError as exc:
            ok = False
            print(f"[FAIL] {name} ({dev.kind}): {exc}")
        finally:
            dev.close()
    print(f"\npolicy: default={config.policy.default.value}, {len(config.policy.rules)} rules")
    return 0 if ok else 1


def _cmd_sim(args: argparse.Namespace) -> int:
    from .sim import run_simulator

    run_simulator(args.host, args.port)
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if path.exists() and not args.force:
        print(f"{path} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    path.write_text(STARTER_CONFIG, encoding="utf-8")
    print(f"wrote {path}")
    return 0


def _cmd_parts(args: argparse.Namespace) -> int:
    from . import catalog

    q = (args.query or "").lower()
    for part in catalog.parts().values():
        if q and q not in " ".join([part.id, part.name, part.category, *part.measures]).lower():
            continue
        kind = "plug-in" if part.connector == "qwiic" else "pins"
        print(f"{part.id:<14} {kind:<8} {part.name}")
    print(f"\nboards: {', '.join(catalog.boards())}")
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    from .catalog import CatalogError
    from .planner import plan_project

    try:
        plan = plan_project(args.board, args.parts)
    except CatalogError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
    else:
        print(plan["wiring_guide"], end="")
    return 1 if plan["errors"] else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="hardware-mcp", description=__doc__)
    p.add_argument("--version", action="version", version=f"hardware-mcp {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="run the MCP server")
    s.add_argument("-c", "--config", default=DEFAULT_CONFIG)
    s.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.set_defaults(func=_cmd_serve)

    c = sub.add_parser("check", help="connect to each device and list its channels")
    c.add_argument("-c", "--config", default=DEFAULT_CONFIG)
    c.add_argument("--read", action="store_true", help="also read every sensor")
    c.set_defaults(func=_cmd_check)

    m = sub.add_parser("sim", help="run the fake-ESP32 simulator on a TCP port")
    m.add_argument("--host", default="127.0.0.1")
    m.add_argument("--port", type=int, default=7777)
    m.set_defaults(func=_cmd_sim)

    i = sub.add_parser("init", help="write a starter hardware-mcp.yaml")
    i.add_argument("path", nargs="?", default="hardware-mcp.yaml")
    i.add_argument("--force", action="store_true")
    i.set_defaults(func=_cmd_init)

    pa = sub.add_parser("parts", help="list the parts catalog")
    pa.add_argument("query", nargs="?", help="filter, for example: temperature, presence, 60 GHz")
    pa.set_defaults(func=_cmd_parts)

    pl = sub.add_parser("plan", help="plan pins, power and wiring for a project")
    pl.add_argument("--board", required=True, help="board id, for example esp32-s3-devkitc-1")
    pl.add_argument("parts", nargs="+", help="part ids, for example sht4x ld2410")
    pl.add_argument("--json", action="store_true", help="print the full plan as JSON")
    pl.set_defaults(func=_cmd_plan)

    args = p.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
