"""Command line: hardware-mcp serve | check | sim | init | parts | new-part | plan | esphome."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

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


def _project(args: argparse.Namespace) -> tuple[str, str, list[str], Any]:
    """(name, board, parts, catalog) from --project FILE, or from --board and part ids."""
    from .catalog import CatalogError
    from .project import build_catalog, load_project

    if args.project:
        proj = load_project(args.project)
        cat = proj.catalog.with_dirs(args.catalog) if args.catalog else proj.catalog
        return proj.name, proj.board, proj.parts, cat
    if not args.board or not args.parts:
        raise CatalogError("Give --project FILE, or --board BOARD and one or more part ids.")
    return args.name or "hardware-project", args.board, args.parts, build_catalog(args.catalog)


def _cmd_parts(args: argparse.Namespace) -> int:
    from .project import build_catalog

    cat = build_catalog(args.catalog)
    q = (args.query or "").lower()
    print(f"{'id':<14} {'connect':<8} {'esphome':<8} name")
    for part in cat.parts.values():
        if q and q not in " ".join([part.id, part.name, part.category, *part.measures]).lower():
            continue
        kind = "plug-in" if part.connector == "qwiic" else "pins"
        src = cat.source("part", part.id)
        mark = "" if src == "built-in" else f"  [{src}]"
        print(f"{part.id:<14} {kind:<8} {'yes' if part.esphome else '-':<8} {part.name}{mark}")
    print(f"\nboards: {', '.join(cat.boards)}")
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    from .planner import plan_project

    _, board, parts, cat = _project(args)
    plan = plan_project(board, parts, cat)
    if args.json:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
    else:
        print(plan["wiring_guide"], end="")
    return 1 if plan["errors"] else 0


def _cmd_esphome(args: argparse.Namespace) -> int:
    from .esphome_gen import esphome_config
    from .planner import plan_project
    from .project import slug

    name, board, parts, cat = _project(args)
    out = esphome_config(plan_project(board, parts, cat), cat, slug(name))
    if args.output:
        Path(args.output).write_text(out["yaml"], encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        print(out["yaml"], end="")
    if out["unsupported_parts"]:
        print(
            "No ESPHome driver in the catalog for: " + ", ".join(out["unsupported_parts"]),
            file=sys.stderr,
        )
    return 0


def _cmd_esphome_secrets(args: argparse.Namespace) -> int:
    from .esphome_gen import write_secrets_template

    path = write_secrets_template(args.folder)
    if path is None:
        print(f"{Path(args.folder) / 'secrets.yaml'} already exists; left unchanged.")
        return 0
    print(
        f"wrote {path}: put your Wi-Fi name and password in it. It is git-ignored; never commit it."
    )
    return 0


def _cmd_new_part(args: argparse.Namespace) -> int:
    from .catalog import CatalogError

    path = Path(args.dir) / "parts" / f"{args.id}.yaml"
    if path.exists():
        raise CatalogError(f"{path} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_part_template(args.id, args.interface), encoding="utf-8")
    print(f"wrote {path}")
    print("Replace every TODO with values from the datasheet: the part won't load until you do.")
    print(f"Then use it with --catalog {args.dir} (CLI) or catalog_dirs: [{args.dir}] (config).")
    return 0


def _part_template(part_id: str, interface: str) -> str:
    head = (
        f"# Part definition. Replace every TODO with values from the datasheet.\n"
        f"# See docs/08-parts-and-planning.md for each field.\n"
        f"id: {part_id}\n"
        f"name: TODO full part name\n"
        f"category: other\n"
        f"measures: []\n"
        f"interface: {interface}\n"
    )
    signals = {
        "digital": "signals:\n  - {pin: OUT, role: digital_in}  # or digital_out for an output\n",
        "analog": "signals:\n  - {pin: AOUT, role: analog_in}\n",
        "onewire": "signals:\n  - {pin: DATA, role: onewire, pull_up_ohms: 4700}\n",
        "pwm": "signals:\n  - {pin: PWM, role: pwm_out}\n",
        "uart": "uart: {baud: TODO}\nsignals:\n  - {pin: TX, role: uart_rx}\n"
        "  - {pin: RX, role: uart_tx}\n",
    }
    if interface == "i2c":
        body = (
            "connector: qwiic  # or pins, if it has no Qwiic / STEMMA QT port\n"
            "i2c:\n  addresses: [TODO]  # 7-bit, default first, such as 0x44\n"
            "  address_select: TODO how to choose another address, or Fixed.\n"
        )
    else:
        body = "connector: pins\n" + signals[interface]
    return (
        head
        + body
        + "power: {rail: TODO, max_current_ma: TODO, logic_voltage: 3.3}  # rail: 3v3 or 5v\n"
        "channels:\n  - {name: TODO, kind: sensor, unit: TODO, range: [TODO, TODO]}\n"
        "libraries: []  # PlatformIO registry ids, owner/name\n"
        "notes:\n  - TODO where these values come from (datasheet section, maker's guide).\n"
        "verified: false  # true only after it has worked on a real board\n"
    )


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

    def catalog_arg(parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--catalog",
            action="append",
            metavar="DIR",
            help="your own folder with parts/ (repeatable)",
        )

    def project_args(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--project", metavar="FILE", help="project file (board, parts, ...)")
        parser.add_argument("--board", help="board id, for example esp32-s3-devkitc-1")
        parser.add_argument("parts", nargs="*", help="part ids, for example sht4x ld2410")
        catalog_arg(parser)

    pa = sub.add_parser("parts", help="list the parts catalog")
    pa.add_argument("query", nargs="?", help="filter, for example: temperature, presence, 60 GHz")
    catalog_arg(pa)
    pa.set_defaults(func=_cmd_parts)

    np = sub.add_parser("new-part", help="write a part template to fill in from a datasheet")
    np.add_argument("id", help="lower-case id, such as my-sensor")
    np.add_argument(
        "--interface", required=True, choices=["i2c", "uart", "onewire", "digital", "analog", "pwm"]
    )
    np.add_argument("--dir", default="catalog", help="catalog folder (default: ./catalog)")
    np.set_defaults(func=_cmd_new_part)

    pl = sub.add_parser("plan", help="plan pins, power and wiring for a project")
    project_args(pl)
    pl.add_argument("--json", action="store_true", help="print the full plan as JSON")
    pl.set_defaults(func=_cmd_plan, name=None)

    ep = sub.add_parser("esphome", help="generate an ESPHome config for a project")
    project_args(ep)
    ep.add_argument("--name", help="device name (default: the project's name)")
    ep.add_argument("-o", "--output", metavar="FILE", help="write here instead of stdout")
    ep.set_defaults(func=_cmd_esphome)

    es = sub.add_parser("esphome-secrets", help="create secrets.yaml for ESPHome (git-ignored)")
    es.add_argument("folder", nargs="?", default=".")
    es.set_defaults(func=_cmd_esphome_secrets)

    args = p.parse_args(argv)
    from .catalog import CatalogError
    from .esphome_gen import ESPHomeError

    try:
        return int(args.func(args) or 0)
    except (CatalogError, ESPHomeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
