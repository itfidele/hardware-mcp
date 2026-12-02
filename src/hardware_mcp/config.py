"""Load and validate hardware-mcp.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .permissions import Policy

DEVICE_TYPES = {"mock", "serial", "homeassistant"}


class ConfigError(ValueError):
    """Raised for an invalid configuration file."""


@dataclass
class DeviceConfig:
    name: str
    type: str
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class Config:
    devices: list[DeviceConfig]
    policy: Policy
    audit_log: Path | None = None
    catalog_dirs: list[Path] = field(default_factory=list)


def _expand_env(options: dict[str, Any]) -> dict[str, Any]:
    """Resolve any ``*_env`` key into its value from the environment.

    ``token_env: HA_TOKEN`` becomes ``token: <value of $HA_TOKEN>`` so secrets
    never live in the config file.
    """
    out: dict[str, Any] = {}
    for key, value in options.items():
        if key.endswith("_env"):
            real_key = key[: -len("_env")]
            env_value = os.environ.get(str(value))
            if env_value is None:
                raise ConfigError(f"Environment variable {value!r} (for {real_key!r}) is not set")
            out[real_key] = env_value
        else:
            out[key] = value
    return out


def parse_config(data: dict[str, Any], base_dir: Path | None = None) -> Config:
    if not isinstance(data, dict):
        raise ConfigError("Config root must be a mapping")
    devices: list[DeviceConfig] = []
    seen: set[str] = set()
    for raw in data.get("devices", []) or []:
        raw = dict(raw)
        name = raw.pop("name", None)
        dtype = raw.pop("type", None)
        if not name or not dtype:
            raise ConfigError(f"Each device needs 'name' and 'type': {raw}")
        if dtype not in DEVICE_TYPES:
            raise ConfigError(
                f"Unknown device type {dtype!r}; expected one of {sorted(DEVICE_TYPES)}"
            )
        if name in seen:
            raise ConfigError(f"Duplicate device name {name!r}")
        seen.add(name)
        devices.append(DeviceConfig(name=name, type=dtype, options=_expand_env(raw)))

    audit = data.get("audit_log")
    audit_path: Path | None = None
    if audit:
        audit_path = Path(os.path.expanduser(str(audit)))
        if not audit_path.is_absolute() and base_dir is not None:
            audit_path = base_dir / audit_path

    catalog_dirs = []
    for raw_dir in data.get("catalog_dirs") or []:
        d = Path(os.path.expanduser(str(raw_dir)))
        catalog_dirs.append(base_dir / d if not d.is_absolute() and base_dir is not None else d)

    return Config(
        devices=devices,
        policy=Policy.from_dict(data.get("policy")),
        audit_log=audit_path,
        catalog_dirs=catalog_dirs,
    )


def load_config(path: str | os.PathLike[str]) -> Config:
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"Config file not found: {p}")
    with p.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return parse_config(data, base_dir=p.parent)
