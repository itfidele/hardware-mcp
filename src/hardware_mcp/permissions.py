"""Permission policy: decides whether an agent may read or write a channel.

Rules are evaluated top to bottom; the first matching rule wins. If no rule
matches, the policy's default effect applies (``deny`` unless configured).
Device and channel patterns use shell-style wildcards (``*``, ``?``, ``[ab]``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from fnmatch import fnmatchcase
from typing import Any

ACTIONS = {"read", "write", "*"}


class Effect(str, Enum):
    ALLOW = "allow"
    CONFIRM = "confirm"  # a human must approve in the MCP client before it runs
    DENY = "deny"


class PolicyError(ValueError):
    """Raised for an invalid policy definition."""


@dataclass(frozen=True)
class Rule:
    effect: Effect
    action: str = "*"
    device: str = "*"
    channel: str = "*"

    def matches(self, action: str, device: str, channel: str) -> bool:
        return (
            (self.action == "*" or self.action == action)
            and fnmatchcase(device, self.device)
            and fnmatchcase(channel, self.channel)
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Rule:
        unknown = set(data) - {"effect", "action", "device", "channel"}
        if unknown:
            raise PolicyError(f"Unknown rule keys: {sorted(unknown)}")
        if "effect" not in data:
            raise PolicyError(f"Rule is missing 'effect': {data}")
        try:
            effect = Effect(str(data["effect"]).lower())
        except ValueError as exc:
            raise PolicyError(f"Invalid effect {data['effect']!r} in rule {data}") from exc
        action = str(data.get("action", "*")).lower()
        if action not in ACTIONS:
            raise PolicyError(f"Invalid action {action!r}; expected one of {sorted(ACTIONS)}")
        return cls(
            effect=effect,
            action=action,
            device=str(data.get("device", "*")),
            channel=str(data.get("channel", "*")),
        )


@dataclass
class Policy:
    rules: list[Rule] = field(default_factory=list)
    default: Effect = Effect.DENY

    def decide(self, action: str, device: str, channel: str) -> Effect:
        for rule in self.rules:
            if rule.matches(action, device, channel):
                return rule.effect
        return self.default

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Policy:
        data = data or {}
        try:
            default = Effect(str(data.get("default", "deny")).lower())
        except ValueError as exc:
            raise PolicyError(f"Invalid default effect {data.get('default')!r}") from exc
        rules = [Rule.from_dict(r) for r in data.get("rules", []) or []]
        return cls(rules=rules, default=default)
