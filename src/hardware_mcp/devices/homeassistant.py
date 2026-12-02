"""Expose Home Assistant entities as channels via its REST API.

Each entity id (``switch.desk_fan``, ``sensor.office_temp``) is a channel.
Writes map to services: ``lock.*`` -> lock/unlock, everything else -> turn_on/turn_off.
"""

from __future__ import annotations

from typing import Any

import httpx

from .base import Channel, Device, DeviceError
from .mock import coerce_switch

SENSOR_DOMAINS = {"sensor", "binary_sensor", "weather", "sun", "person", "device_tracker"}
ACTUATOR_DOMAINS = {"switch", "light", "fan", "lock", "input_boolean", "cover", "media_player"}

_NO_ALLOWLIST = object()  # `entities:` absent from the config


class HomeAssistantDevice(Device):
    def __init__(
        self,
        name: str,
        url: str,
        token: str,
        entities: Any = _NO_ALLOWLIST,
        timeout: float = 5.0,
        transport: httpx.BaseTransport | None = None,
        **_: Any,
    ) -> None:
        super().__init__(name)
        # The allowlist fails closed: only a config with no `entities:` key exposes
        # every entity. `entities: []`, or an `entities:` whose items are all
        # commented out (YAML null), exposes nothing.
        self.entities: list[str] | None
        if entities is _NO_ALLOWLIST:
            self.entities = None
        elif entities is None:
            self.entities = []
        elif isinstance(entities, str):
            self.entities = [entities]
        else:
            self.entities = [str(e) for e in entities]
        self._client = httpx.Client(
            base_url=url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def _get(self, path: str) -> Any:
        try:
            r = self._client.get(path)
        except httpx.HTTPError as exc:
            raise DeviceError(f"{self.name}: cannot reach Home Assistant: {exc}") from exc
        if r.status_code == 404:
            raise DeviceError(f"{self.name}: not found: {path}")
        if r.status_code >= 400:
            raise DeviceError(f"{self.name}: HTTP {r.status_code}: {r.text[:200]}")
        return r.json()

    @staticmethod
    def _channel_for(entity_id: str, attributes: dict[str, Any] | None = None) -> Channel | None:
        domain = entity_id.split(".", 1)[0]
        attributes = attributes or {}
        if domain in ACTUATOR_DOMAINS:
            kind, writable = "actuator", True
        elif domain in SENSOR_DOMAINS:
            kind, writable = "sensor", False
        else:
            return None
        return Channel(
            name=entity_id,
            kind=kind,
            writable=writable,
            unit=attributes.get("unit_of_measurement"),
            description=attributes.get("friendly_name"),
        )

    def describe(self) -> list[Channel]:
        if self.entities is not None:
            states = [self._get(f"/api/states/{e}") for e in self.entities]
        else:
            states = self._get("/api/states")
        channels = []
        for s in states:
            ch = self._channel_for(s["entity_id"], s.get("attributes"))
            if ch is not None:
                channels.append(ch)
        return channels

    def _check_allowed(self, entity_id: str) -> None:
        if self.entities is not None and entity_id not in self.entities:
            raise DeviceError(f"entity {entity_id!r} is not exposed by this device config")

    def read(self, channel: str) -> Any:
        self._check_allowed(channel)
        s = self._get(f"/api/states/{channel}")
        unit = (s.get("attributes") or {}).get("unit_of_measurement")
        return {"state": s.get("state"), "unit": unit} if unit else s.get("state")

    def write(self, channel: str, value: Any) -> Any:
        self._check_allowed(channel)
        domain = channel.split(".", 1)[0]
        if domain not in ACTUATOR_DOMAINS:
            raise DeviceError(f"{channel!r} is read-only")
        on = coerce_switch(value)
        if domain == "lock":
            service = "lock" if on else "unlock"
        elif domain == "cover":
            service = "open_cover" if on else "close_cover"
        else:
            service = "turn_on" if on else "turn_off"
        try:
            r = self._client.post(f"/api/services/{domain}/{service}", json={"entity_id": channel})
        except httpx.HTTPError as exc:
            raise DeviceError(f"{self.name}: cannot reach Home Assistant: {exc}") from exc
        if r.status_code >= 400:
            raise DeviceError(f"{self.name}: HTTP {r.status_code}: {r.text[:200]}")
        return {"service": f"{domain}.{service}", "entity_id": channel}
