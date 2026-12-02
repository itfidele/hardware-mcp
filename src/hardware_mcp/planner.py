"""Pin planner: assign safe pins, check power, and write a wiring guide.

Pure data in, data out: nothing here touches hardware. The plan is what the AI
shows the user before anything is wired, and later what firmware is built from.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .catalog import BUILT_IN, Board, Catalog, Part, Signal, builtin

QWIIC_WIRES = [("black", "GND"), ("red", "3V3"), ("blue", "SDA"), ("yellow", "SCL")]
BOARD_INPUTS = {"digital_in", "analog_in", "uart_rx", "onewire"}  # lines the board reads
ROLE_TEXT = {
    "digital_in": "board reads it",
    "digital_out": "board drives it",
    "analog_in": "analog input (ADC1)",
    "pwm_out": "PWM output",
    "onewire": "1-Wire data",
    "uart_rx": "board receives (UART RX)",
    "uart_tx": "board sends (UART TX)",
}


@dataclass
class _Instance:
    name: str
    part: Part


def _instances(part_ids: list[str], catalog: Catalog) -> list[_Instance]:
    seen: dict[str, int] = {}
    out = []
    for pid in part_ids:
        part = catalog.get_part(pid)
        seen[pid] = seen.get(pid, 0) + 1
        out.append(_Instance(pid if seen[pid] == 1 else f"{pid}_{seen[pid]}", part))
    return out


def _pick(role: str, free: list[int], board: Board) -> int | None:
    """Choose a pin for a role. Keep ADC1 pins for analog parts and input-only
    pins for inputs, so scarce pins are spent last."""
    if role == "analog_in":
        candidates = [g for g in free if g in board.adc1]
    elif role in ("digital_in", "uart_rx"):
        candidates = (
            [g for g in free if g in board.input_only]
            + [g for g in free if g not in board.input_only and g not in board.adc1]
            + [g for g in free if g not in board.input_only and g in board.adc1]
        )
    else:  # the board drives the line, or it's bidirectional (1-Wire)
        outputs = [g for g in free if g not in board.input_only]
        candidates = [g for g in outputs if g not in board.adc1] + [
            g for g in outputs if g in board.adc1
        ]
    return candidates[0] if candidates else None


def _ohms(value: int) -> str:
    return f"{value / 1000:g} kΩ" if value >= 1000 else f"{value} Ω"


def plan_project(
    board_id: str, part_ids: list[str], catalog: Catalog | None = None
) -> dict[str, Any]:
    """Plan pins, power and wiring for ``part_ids`` on ``board_id``.

    Raises CatalogError for an unknown board or part. Problems with the
    combination (no free pin, address clash, over budget) are returned in
    ``errors`` and ``warnings`` so the AI can adjust the plan with the user.
    ``catalog`` defaults to the built-in one; pass one with your own folders
    or custom parts added.
    """
    catalog = catalog or builtin()
    board = catalog.get_board(board_id)
    instances = _instances(part_ids, catalog)
    errors: list[str] = []
    warnings: list[str] = []
    extra: list[str] = []
    pins: list[dict[str, Any]] = []
    wired: list[dict[str, Any]] = []

    # -- I2C bus (all plug-in parts share it) ---------------------------------
    i2c = [i for i in instances if i.part.interface == "i2c"]
    taken: dict[int, str] = {}
    bus: list[dict[str, Any]] = []
    for inst in i2c:
        spec = inst.part.i2c
        assert spec is not None
        address = next((a for a in spec.addresses if a not in taken), None)
        if address is None:
            owners = ", ".join(f"{taken[a]} (0x{a:02X})" for a in spec.addresses)
            errors.append(
                f"{inst.name}: every address it supports is already used by {owners}. "
                f"{spec.address_select or ''} Or add a Qwiic I2C multiplexer (TCA9548A)."
            )
            continue
        taken[address] = inst.name
        entry: dict[str, Any] = {"part": inst.name, "address": f"0x{address:02X}"}
        if address != spec.addresses[0]:
            entry["set_address"] = spec.address_select
        bus.append(entry)
    if i2c:
        pins += [
            {"gpio": board.i2c.sda, "use": "I2C SDA (Qwiic blue)", "parts": [i.name for i in i2c]},
            {
                "gpio": board.i2c.scl,
                "use": "I2C SCL (Qwiic yellow)",
                "parts": [i.name for i in i2c],
            },
        ]

    uart_parts = [i.name for i in instances if i.part.interface == "uart"]
    if len(uart_parts) > board.uarts_free:
        errors.append(
            f"{len(uart_parts)} serial (UART) parts ({', '.join(uart_parts)}) but this board has "
            f"only {board.uarts_free} free hardware UARTs. Drop one, or pick a plug-in alternative."
        )

    # -- wired parts ------------------------------------------------------------
    used = set(board.reserved) | {board.i2c.sda, board.i2c.scl}
    free = [g for g in board.gpio if g not in used]
    for inst in instances:
        if inst.part.interface == "i2c":
            continue
        connections: list[dict[str, Any]] = []
        for sig in inst.part.signals:
            gpio = _pick(sig.role, free, board)
            if gpio is None:
                errors.append(f"{inst.name} {sig.pin}: no free pin left for {ROLE_TEXT[sig.role]}.")
                continue
            free.remove(gpio)
            pins.append({"gpio": gpio, "use": f"{inst.name} {sig.pin}", "parts": [inst.name]})
            connections.append(_connection(inst, sig, gpio, board, extra, warnings))
        wired.append({"part": inst.name, "id": inst.part.id, "connections": connections})

    # -- power ---------------------------------------------------------------------
    totals = {"3v3": 0.0, "5v": 0.0}
    for inst in instances:
        totals[inst.part.power.rail] += inst.part.power.max_current_ma
    power = {}
    for rail, total in totals.items():
        budget = board.budget_ma.get(rail, 0)  # type: ignore[call-overload]
        power[rail] = {"estimated_peak_ma": round(total, 1), "budget_ma": budget}
        if total > budget:
            warnings.append(
                f"{board.rail_labels[rail]} rail: parts may draw up to {total:g} mA, more than "  # type: ignore[index]
                f"the {budget} mA budget. Use a separate supply for the hungriest parts "
                "(connect its GND to the board's GND)."
            )

    libraries = sorted({lib for inst in instances for lib in inst.part.libraries})
    outside = sorted(
        {i.part.id for i in instances if catalog.source("part", i.part.id) != BUILT_IN}
    )
    if outside:
        warnings.append(
            "From your own catalog or description, not the built-in one: "
            + ", ".join(outside)
            + ". "
            "Check their pins, voltages and addresses against each datasheet."
        )
    unverified = sorted({i.part.id for i in instances if not i.part.verified})
    if unverified:
        warnings.append(
            "Not yet verified on real hardware: " + ", ".join(unverified) + ". "
            "Double-check the wiring against the part's own label before powering on."
        )

    plan: dict[str, Any] = {
        "board": board.summary(),
        "parts": [{"name": i.name, "id": i.part.id, "part": i.part.name} for i in instances],
        "i2c": {"sda": board.i2c.sda, "scl": board.i2c.scl, "devices": bus} if i2c else None,
        "wired_parts": wired,
        "pins": sorted(pins, key=lambda p: p["gpio"]),
        "power": power,
        "extra_components": extra,
        "firmware": {"pio_env": board.pio_env, "libraries": libraries},
        "warnings": warnings,
        "errors": errors,
    }
    plan["wiring_guide"] = wiring_guide(board, instances, plan)
    return plan


def _connection(
    inst: _Instance,
    sig: Signal,
    gpio: int,
    board: Board,
    extra: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    conn: dict[str, Any] = {"part_pin": sig.pin, "gpio": gpio, "role": sig.role}
    if sig.pull_up_ohms:
        note = f"{_ohms(sig.pull_up_ohms)} resistor from {inst.name} {sig.pin} (GPIO{gpio}) to 3V3"
        extra.append(note)
        conn["note"] = f"plus a {_ohms(sig.pull_up_ohms)} resistor to 3V3"
    logic = inst.part.power.logic_voltage
    if sig.role in BOARD_INPUTS and logic > board.logic_voltage:
        warnings.append(
            f"{inst.name} {sig.pin} outputs {logic:g} V but the board's pins take "
            f"{board.logic_voltage:g} V: it would damage GPIO{gpio}."
        )
        extra.append(
            f"Level shifter, or a 1 kΩ (series) / 2 kΩ (to GND) divider, between "
            f"{inst.name} {sig.pin} and GPIO{gpio}"
        )
        conn["note"] = "through a level shifter or 1 kΩ / 2 kΩ divider"
    return conn


def wiring_guide(board: Board, instances: list[_Instance], plan: dict[str, Any]) -> str:
    """Step-by-step wiring instructions in Markdown."""
    rails = board.rail_labels
    lines = [f"# Wiring guide: {board.name}", ""]
    if plan["errors"]:
        lines += ["**Fix these before wiring:**", ""]
        lines += [f"- {e}" for e in plan["errors"]] + [""]
    lines += ["**Unplug USB first.** Wire everything with the board unpowered.", ""]

    step = 1
    if plan["i2c"] and plan["i2c"]["devices"]:
        devices = plan["i2c"]["devices"]
        sda, scl = plan["i2c"]["sda"], plan["i2c"]["scl"]
        lines += [f"## {step}. Plug-in parts (Qwiic / STEMMA QT)", ""]
        step += 1
        if board.qwiic_port:
            lines += ["Plug the first part into the board's Qwiic port.", ""]
        else:
            lines += [
                "This board has no Qwiic port. Connect the first part with a "
                "Qwiic / STEMMA QT to female-jumper cable:",
                "",
                "| Wire | Board pin |",
                "|---|---|",
            ]
            target = {"GND": "GND", "3V3": rails["3v3"], "SDA": f"GPIO{sda} (SDA)",
                      "SCL": f"GPIO{scl} (SCL)"}  # fmt: skip
            lines += [f"| {color} | {target[sig]} |" for color, sig in QWIIC_WIRES]
            lines.append("")
        chain = " → ".join(d["part"] for d in devices)
        lines += [
            f"Then chain the parts with Qwiic cables, port to port: board → {chain}.",
            "",
        ]
        for d in devices:
            line = f"- {d['part']}: address {d['address']}"
            if d.get("set_address"):
                line += f". **Change its address first:** {d['set_address']}"
            lines.append(line)
        lines.append("")

    by_name = {i.name: i for i in instances}
    for w in plan["wired_parts"]:
        part = by_name[w["part"]].part
        lines += [f"## {step}. {w['part']}: {part.name}", ""]
        step += 1
        lines += ["| Part pin | Board pin | Note |", "|---|---|---|"]
        lines.append(f"| VCC | {rails[part.power.rail]} | power |")
        lines.append("| GND | GND | |")
        for c in w["connections"]:
            note = c.get("note") or ROLE_TEXT[c["role"]]
            lines.append(f"| {c['part_pin']} | GPIO{c['gpio']} | {note} |")
        lines.append("")
        lines += [f"- {n}" for n in part.notes] + ([""] if part.notes else [])

    if plan["extra_components"]:
        lines += [f"## {step}. Extra components", ""]
        step += 1
        lines += [f"- {e}" for e in plan["extra_components"]] + [""]

    lines += ["## Power", ""]
    for rail, p in plan["power"].items():
        if p["estimated_peak_ma"]:
            lines.append(
                f"- {rails[rail]}: up to {p['estimated_peak_ma']:g} mA of a "
                f"{p['budget_ma']} mA budget"
            )
    lines.append("")
    if plan["warnings"]:
        lines += ["## Warnings", ""] + [f"- {w}" for w in plan["warnings"]] + [""]
    lines += [
        "## Check before plugging in USB",
        "",
        "- [ ] No wire connects 5V to a GPIO pin.",
        "- [ ] Every part's GND goes to the board's GND.",
        "- [ ] Each VCC goes to the rail in the tables above (3V3 or 5V).",
    ]
    return "\n".join(lines) + "\n"
