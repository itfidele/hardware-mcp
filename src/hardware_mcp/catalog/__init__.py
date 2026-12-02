"""Parts catalog and board profiles: the tested data the AI plans from.

Every part and board is one YAML file in ``parts/`` or ``boards/``, validated
against the models below. Conventions (see docs/08-parts-and-planning.md):

- Plug-in parts use the Qwiic / STEMMA QT connector: JST-SH 4-pin, 3.3 V, I2C.
- I2C addresses are 7-bit.
- Units are SI symbols; ``device_class`` uses Home Assistant's sensor classes.
- ``library`` is a PlatformIO registry id (``owner/name``).
- ``verified: true`` only after a person has run the part on a real board.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:  # Python 3.11+ location; only needed for type checking
    from importlib.resources.abc import Traversable

Rail = Literal["3v3", "5v"]
Role = Literal[
    "digital_in",  # board reads a logic level (motion OUT, presence OUT)
    "digital_out",  # board drives a logic level (relay IN)
    "analog_in",  # board reads a voltage with its ADC
    "pwm_out",  # board drives PWM (servo, dimmer)
    "onewire",  # Dallas 1-Wire data line
    "uart_rx",  # board receives: connect to the part's TX
    "uart_tx",  # board transmits: connect to the part's RX
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Power(_Model):
    rail: Rail = Field(description="Board rail to connect the part's VCC/VIN to")
    max_current_ma: float = Field(description="Planning estimate of peak current")
    logic_voltage: float = Field(3.3, description="Voltage of the part's output signals")


class ChannelSpec(_Model):
    name: str
    kind: Literal["sensor", "actuator"]
    unit: str | None = None
    device_class: str | None = None
    range: tuple[float, float] | None = Field(
        None, description="Plausible values: a reading outside this suggests a fault"
    )
    description: str | None = None


class ChipId(_Model):
    reg: int = Field(alias="register", description="Register to read")
    value: int = Field(description="Value that identifies the chip")


class I2CSpec(_Model):
    addresses: list[int] = Field(min_length=1, description="7-bit addresses, default first")
    address_select: str | None = Field(None, description="How to pick another address")
    chip_id: ChipId | None = Field(None, description="Register that identifies the chip")


class UARTSpec(_Model):
    baud: int


class Signal(_Model):
    pin: str = Field(description="Label printed on the part, such as OUT or TX")
    role: Role
    pull_up_ohms: int | None = Field(None, description="Resistor from this line to 3V3")


class Part(_Model):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$", description="Lower-case id, such as sht4x")
    name: str
    category: Literal["environment", "air", "light", "distance", "motion", "presence", "power",
                      "display", "output", "soil", "other"]  # fmt: skip
    measures: list[str] = []
    interface: Literal["i2c", "uart", "onewire", "digital", "analog", "pwm"]
    connector: Literal["qwiic", "pins"]
    i2c: I2CSpec | None = None
    uart: UARTSpec | None = None
    signals: list[Signal] = []
    power: Power
    channels: list[ChannelSpec] = []
    libraries: list[str] = Field([], description="PlatformIO registry ids (owner/name)")
    esphome: dict[str, Any] | None = Field(
        None,
        description="ESPHome config snippet. Placeholders: {name}, {address}, {pin:<LABEL>}, "
        "{uart_id}, {bus_id}",
    )
    notes: list[str] = []
    verified: bool = False

    @model_validator(mode="after")
    def _consistent(self) -> Part:
        if (self.interface == "i2c") != (self.i2c is not None):
            raise ValueError("i2c settings are required for, and only for, I2C parts")
        if self.connector == "qwiic" and self.interface != "i2c":
            raise ValueError("Qwiic / STEMMA QT parts must use I2C")
        if self.interface == "uart" and self.uart is None:
            raise ValueError("UART parts need uart.baud")
        if self.interface != "i2c" and not self.signals:
            raise ValueError("non-I2C parts need at least one signal")
        return self

    def summary(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "measures": self.measures,
            "connector": "Qwiic / STEMMA QT (plug-in)" if self.connector == "qwiic" else "pins",
            "verified": self.verified,
        }


class I2CPins(_Model):
    sda: int
    scl: int


class Board(_Model):
    id: str
    name: str
    chip: str
    pio_board: str = Field(description="PlatformIO / ESPHome board id, such as esp32dev")
    pio_env: str | None = Field(None, description="Environment in firmware/esp32/platformio.ini")
    logic_voltage: float = 3.3
    qwiic_port: bool = False
    i2c: I2CPins
    gpio: list[int] = Field(description="GPIOs on the headers, in order of preference")
    reserved: dict[int, str] = Field(description="GPIOs that must not be used, and why")
    input_only: list[int] = []
    uarts_free: int = Field(2, description="Hardware UARTs free for parts")
    adc1: list[int] = Field(description="ADC pins that keep working while Wi-Fi is on")
    budget_ma: dict[Rail, int] = Field(description="Conservative current budget for parts")
    rail_labels: dict[Rail, str] = Field(
        {"3v3": "3V3", "5v": "5V"}, description="How the power pins are labelled on the board"
    )
    notes: list[str] = []

    def summary(self) -> dict[str, object]:
        return {"id": self.id, "name": self.name, "chip": self.chip}


class CatalogError(ValueError):
    """Unknown part or board, or an invalid catalog file."""


BUILT_IN = "built-in"


def _load(folder: Traversable, kind: str, model: type[_Model], where: str) -> dict[str, _Model]:
    items: dict[str, _Model] = {}
    for entry in sorted(folder.iterdir(), key=lambda e: e.name):
        if not entry.name.endswith(".yaml"):
            continue
        label = f"{where}/{kind}/{entry.name}"
        try:
            item = model.model_validate(yaml.safe_load(entry.read_text(encoding="utf-8")))
        except (ValueError, yaml.YAMLError) as exc:
            raise CatalogError(f"{label}: {exc}") from exc
        if f"{item.id}.yaml" != entry.name:  # type: ignore[attr-defined]
            raise CatalogError(f"{label}: id must match the file name")
        items[item.id] = item  # type: ignore[attr-defined]
    return items


def _lookup(kind: str, key: str, table: Mapping[str, _Model]) -> _Model:
    if key in table:
        return table[key]
    close = [k for k in table if key.lower() in k or k in key.lower()]
    hint = f" Did you mean {close}?" if close else f" Known {kind}s: {sorted(table)}"
    raise CatalogError(f"Unknown {kind} {key!r}.{hint}")


@dataclass(frozen=True)
class Catalog:
    """Parts and boards from the built-in catalog, your own folders, and custom parts.

    Ids must be unique across all sources: a clash is an error, never a silent
    override, so nobody plans with different data than they think.
    """

    parts: Mapping[str, Part]
    boards: Mapping[str, Board]
    sources: Mapping[str, str] = field(default_factory=dict)  # "part:<id>" -> where from

    def get_part(self, part_id: str) -> Part:
        return _lookup("part", part_id, self.parts)  # type: ignore[return-value]

    def get_board(self, board_id: str) -> Board:
        return _lookup("board", board_id, self.boards)  # type: ignore[return-value]

    def source(self, kind: str, item_id: str) -> str:
        return self.sources.get(f"{kind}:{item_id}", BUILT_IN)

    def _merge(self, kind: str, new: Mapping[str, _Model], where: str) -> dict[str, _Model]:
        table: dict[str, _Model] = dict(self.parts if kind == "part" else self.boards)
        for item_id, item in new.items():
            if item_id in table:
                raise CatalogError(
                    f"{where}: {kind} id {item_id!r} is already in the catalog "
                    f"({self.source(kind, item_id)}). Choose another id."
                )
            table[item_id] = item
        return table

    def with_dirs(self, dirs: list[str | Path]) -> Catalog:
        """Add each folder's parts/*.yaml and boards/*.yaml."""
        cat = self
        for d in dirs:
            root = Path(d).expanduser()
            if not (root / "parts").is_dir() and not (root / "boards").is_dir():
                raise CatalogError(f"{root}: expected a parts/ or boards/ folder inside it")
            new_parts = _load(root / "parts", "parts", Part, str(root)) if (
                root / "parts").is_dir() else {}  # fmt: skip
            new_boards = _load(root / "boards", "boards", Board, str(root)) if (
                root / "boards").is_dir() else {}  # fmt: skip
            sources = dict(cat.sources)
            sources.update({f"part:{k}": str(root) for k in new_parts})
            sources.update({f"board:{k}": str(root) for k in new_boards})
            cat = Catalog(
                parts=cat._merge("part", new_parts, str(root)),  # type: ignore[arg-type]
                boards=cat._merge("board", new_boards, str(root)),  # type: ignore[arg-type]
                sources=sources,
            )
        return cat

    def with_parts(self, custom: list[Part], where: str = "custom") -> Catalog:
        """Add parts described inline, for example by the AI from a datasheet."""
        new = {p.id: p for p in custom}
        if len(new) != len(custom):
            raise CatalogError("custom_parts: two custom parts share an id")
        sources = dict(self.sources)
        sources.update({f"part:{k}": where for k in new})
        return Catalog(
            parts=self._merge("part", new, where),  # type: ignore[arg-type]
            boards=self.boards,
            sources=sources,
        )


@cache
def builtin() -> Catalog:
    root = resources.files(__name__)
    return Catalog(
        parts=_load(root / "parts", "parts", Part, BUILT_IN),  # type: ignore[arg-type]
        boards=_load(root / "boards", "boards", Board, BUILT_IN),  # type: ignore[arg-type]
    )


def parts() -> Mapping[str, Part]:
    return builtin().parts


def boards() -> Mapping[str, Board]:
    return builtin().boards


def get_part(part_id: str) -> Part:
    return builtin().get_part(part_id)


def get_board(board_id: str) -> Board:
    return builtin().get_board(board_id)
