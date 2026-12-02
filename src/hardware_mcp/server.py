"""The MCP server: exposes devices as tools, gated by the permission policy."""

from typing import Annotated, Any

import anyio.to_thread
from mcp.server.mcpserver import Elicit, ElicitationResult, MCPServer, Resolve
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from . import __version__
from .audit import AuditLog
from .config import Config
from .devices import Device, DeviceError, build_devices
from .permissions import Effect

INSTRUCTIONS = """\
HardwareMCP gives you access to real physical hardware. Actions can have real-world
effects (switching relays, unlocking doors, running motors).
- Call list_devices, then describe_device, before reading or writing.
- Call get_policy to see what you are allowed to do; do not retry denied actions.
- Some writes require a human to approve them in the client; explain why you want
  the action before calling write_channel.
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
