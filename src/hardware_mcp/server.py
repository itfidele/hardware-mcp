"""The MCP server: exposes devices as tools, gated by the permission policy."""

from typing import Annotated, Any

import anyio.to_thread
from mcp.server.mcpserver import Elicit, ElicitationResult, MCPServer, Resolve
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from . import __version__, catalog
from .audit import AuditLog
from .config import Config
from .devices import Device, DeviceError, build_devices
from .esphome_gen import ESPHomeError
from .esphome_gen import esphome_config as make_esphome
from .permissions import Effect
from .planner import plan_project as make_plan
from .project import build_catalog, slug

INSTRUCTIONS = """\
HardwareMCP gives you access to real physical hardware. Actions can have real-world
effects (switching relays, unlocking doors, running motors).
- Call list_devices, then describe_device, before reading or writing.
- Call get_policy to see what you are allowed to do; do not retry denied actions.
- Some writes require a human to approve them in the client; explain why you want
  the action before calling write_channel.

To help someone build a new hardware project:
- Choose parts with list_parts and get_part. Prefer plug-in (Qwiic / STEMMA QT) parts.
- Call plan_project for the board and parts. Never invent pin numbers or wiring:
  use the plan, and show the user its wiring_guide before they wire anything.
- Resolve the plan's errors with the user, and point out its warnings, especially
  parts not yet verified on real hardware.
- For a sensor not in the catalog, describe it in custom_parts from its datasheet,
  using a similar catalog part (get_part) as the template. Never guess values the
  datasheet doesn't give; ask the user instead.
- For firmware, esphome_config turns the plan into an ESPHome config with
  community-tested drivers. Uploading is the user's step: never run it yourself
  without their approval.
"""

Value = bool | int | float | str


class Approval(BaseModel):
    """Form shown to the human when a rule's effect is 'confirm'."""

    approve: bool = Field(description="Allow the AI agent to perform this hardware action?")


def create_server(
    config: Config,
    devices: dict[str, Device] | None = None,
    name: str = "hardware-mcp",
) -> MCPServer:
    devices = devices if devices is not None else build_devices(config)
    policy = config.policy
    audit = AuditLog(config.audit_log)

    cat = build_catalog(config.catalog_dirs)  # built-in parts plus your own folders
    server = MCPServer(name, instructions=INSTRUCTIONS, version=__version__)

    def get_device(device: str) -> Device:
        if device not in devices:
            raise ToolError(f"Unknown device {device!r}. Known devices: {sorted(devices)}")
        return devices[device]

    async def run(fn: Any, *args: Any) -> Any:
        try:
            return await anyio.to_thread.run_sync(fn, *args)
        except DeviceError as exc:
            raise ToolError(str(exc)) from exc

    # -- confirmation resolvers ---------------------------------------------
    # A resolver runs before the tool body. It asks the human (MCP elicitation)
    # only when the matching policy rule says "confirm". If the client does not
    # support elicitation, the call fails: confirm-rules fail closed.
    # Each gate checks the device first, so the human is never asked to approve
    # a call that would fail anyway (a ToolError from a resolver ends the call).
    def read_gate(device: str, channel: str) -> Any:
        get_device(device)
        if policy.decide("read", device, channel) is Effect.CONFIRM:
            return Elicit(f"AI agent wants to READ '{channel}' on '{device}'. Allow?", Approval)
        return Approval(approve=True)

    def write_gate(device: str, channel: str, value: Value) -> Any:
        get_device(device)
        if policy.decide("write", device, channel) is Effect.CONFIRM:
            return Elicit(
                f"AI agent wants to set '{channel}' on '{device}' to {value!r}. Allow?", Approval
            )
        return Approval(approve=True)

    def enforce(
        action: str, device: str, channel: str, approval: ElicitationResult[Approval], **extra: Any
    ) -> Effect:
        effect = policy.decide(action, device, channel)
        base = {"action": action, "device": device, "channel": channel, "effect": effect.value}
        if effect is Effect.DENY:
            audit.record(**base, **extra, outcome="denied")
            raise ToolError(
                f"Policy denies {action} on {device}/{channel}. Ask the user to change the policy."
            )
        if effect is Effect.CONFIRM:
            approved = approval.action == "accept" and bool(
                getattr(approval, "data", None) and approval.data.approve
            )
            if not approved:
                audit.record(**base, **extra, outcome="declined")
                raise ToolError(f"The user did not approve {action} on {device}/{channel}.")
        return effect

    # -- tools ----------------------------------------------------------------
    @server.tool(description="List configured hardware devices.")
    async def list_devices() -> dict[str, Any]:
        return {"devices": [{"name": n, "type": d.kind} for n, d in sorted(devices.items())]}

    @server.tool(description="List the channels (sensors and actuators) a device exposes.")
    async def describe_device(device: str) -> dict[str, Any]:
        dev = get_device(device)
        channels = await run(dev.describe)
        return {"device": device, "channels": [c.to_dict() for c in channels]}

    # -- project planning (read-only: no hardware is touched) ----------------------
    def catalog_call(fn: Any, *args: Any) -> Any:
        try:
            return fn(*args)
        except (catalog.CatalogError, ESPHomeError) as exc:
            raise ToolError(str(exc)) from exc

    def with_custom(custom_parts: list[catalog.Part] | None) -> catalog.Catalog:
        return catalog_call(cat.with_parts, custom_parts) if custom_parts else cat

    @server.tool(description="List the boards HardwareMCP can plan projects for.")
    async def list_boards() -> dict[str, Any]:
        return {"boards": [{**b.summary(), "notes": b.notes} for b in cat.boards.values()]}

    @server.tool(
        description=(
            "Search the parts catalog of sensors, radars, displays and outputs. `query` matches "
            "what a part measures (temperature, presence, distance, co2...), its category or "
            "its name (for example '60 GHz'). Set plug_in_only for Qwiic / STEMMA QT parts."
        )
    )
    async def list_parts(query: str | None = None, plug_in_only: bool = False) -> dict[str, Any]:
        q = (query or "").lower()
        found = []
        for p in cat.parts.values():
            text = " ".join([p.id, p.name, p.category, *p.measures]).lower()
            if q and q not in text:
                continue
            if plug_in_only and p.connector != "qwiic":
                continue
            found.append({**p.summary(), "esphome": p.esphome is not None})
        return {"parts": found, "count": len(found)}

    @server.tool(
        description="Full details of one part: connection, power, I2C address, channels, "
        "libraries, ESPHome snippet and notes. Use it as a template for custom_parts."
    )
    async def get_part(part: str) -> dict[str, Any]:
        p = catalog_call(cat.get_part, part)
        data = p.model_dump(by_alias=True, exclude_none=True)
        if p.i2c:
            data["i2c"]["addresses"] = [f"0x{a:02X}" for a in p.i2c.addresses]
        data["source"] = cat.source("part", p.id)
        return data

    custom_help = (
        " For a sensor not in the catalog, describe it in custom_parts from its datasheet "
        "(same fields as get_part returns; leave verified false) and list its id in parts."
    )

    @server.tool(
        description=(
            "Plan a hardware project before anything is wired: assigns safe pins on the board, "
            "checks I2C addresses, UART count, signal voltages and the power budget, and returns "
            "a step-by-step wiring_guide (Markdown) to show the user. Read-only." + custom_help
        )
    )
    async def plan_project(
        board: str, parts: list[str], custom_parts: list[catalog.Part] | None = None
    ) -> dict[str, Any]:
        return catalog_call(make_plan, board, parts, with_custom(custom_parts))

    @server.tool(
        description=(
            "Generate an ESPHome configuration (YAML) for a planned project. ESPHome builds the "
            "firmware with community-tested drivers and uploads it; the board then joins Wi-Fi. "
            "Returns the YAML to save as file_name, plus parts ESPHome has no driver for. "
            "Read-only: it neither builds nor uploads anything." + custom_help
        )
    )
    async def esphome_config(
        board: str,
        parts: list[str],
        name: str = "hardware-project",
        custom_parts: list[catalog.Part] | None = None,
    ) -> dict[str, Any]:
        project_cat = with_custom(custom_parts)
        plan = catalog_call(make_plan, board, parts, project_cat)
        out = catalog_call(make_esphome, plan, project_cat, slug(name))
        out["plan_warnings"] = plan["warnings"]
        out["next_steps"] = [
            f"Save the YAML as {out['file_name']} in an empty project folder.",
            "Run `hardware-mcp esphome-secrets <folder>` to create secrets.yaml (git-ignored), "
            "then put your Wi-Fi name and password in it.",
            "Wire the parts as in plan_project's wiring_guide, with USB unplugged.",
            f"Ask the user to run `esphome run {out['file_name']}` themselves: the first upload "
            "goes over USB, later ones over Wi-Fi.",
        ]
        return out

    @server.tool(description="Show what the agent may read or write (allow / confirm / deny).")
    async def get_policy() -> dict[str, Any]:
        return {
            "default": policy.default.value,
            "rules": [
                {
                    "action": r.action,
                    "device": r.device,
                    "channel": r.channel,
                    "effect": r.effect.value,
                }
                for r in policy.rules
            ],
            "note": "First matching rule wins. 'confirm' requires human approval in the client.",
        }

    @server.tool(description="Read the current value of a sensor or actuator channel.")
    async def read_channel(
        device: str,
        channel: str,
        approval: Annotated[ElicitationResult[Approval], Resolve(read_gate)],
    ) -> dict[str, Any]:
        dev = get_device(device)
        effect = enforce("read", device, channel, approval)
        try:
            value = await run(dev.read, channel)
        except ToolError as exc:
            audit.record(
                action="read", device=device, channel=channel, outcome="error", error=str(exc)
            )
            raise
        if effect is Effect.CONFIRM:
            audit.record(action="read", device=device, channel=channel, outcome="ok", value=value)
        return {"device": device, "channel": channel, "value": value}

    @server.tool(
        description=(
            "Set an actuator channel (e.g. relay on/off, fan speed). Has real-world effects. "
            "May require human approval."
        )
    )
    async def write_channel(
        device: str,
        channel: str,
        value: Value,
        approval: Annotated[ElicitationResult[Approval], Resolve(write_gate)],
    ) -> dict[str, Any]:
        dev = get_device(device)
        effect = enforce("write", device, channel, approval, value=value)
        try:
            result = await run(dev.write, channel, value)
        except ToolError as exc:
            audit.record(
                action="write",
                device=device,
                channel=channel,
                value=value,
                effect=effect.value,
                outcome="error",
                error=str(exc),
            )
            raise
        audit.record(
            action="write",
            device=device,
            channel=channel,
            value=value,
            effect=effect.value,
            outcome="ok",
            result=result,
        )
        return {"device": device, "channel": channel, "value": result}

    return server
