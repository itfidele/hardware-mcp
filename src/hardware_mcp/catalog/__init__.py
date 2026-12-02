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

from functools import cache
from importlib import resources
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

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
    id: str
    name: str
    category: Literal["environment", "air", "light", "distance", "motion", "presence", "power",
                      "display", "output", "soil"]  # fmt: skip
    measures: list[str] = []
    interface: Literal["i2c", "uart", "onewire", "digital", "analog", "pwm"]
    connector: Literal["qwiic", "pins"]
    i2c: I2CSpec | None = None
    uart: UARTSpec | None = None
    signals: list[Signal] = []
    power: Power
    channels: list[ChannelSpec]
    libraries: list[str] = Field([], description="PlatformIO registry ids (owner/name)")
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


def _load(kind: str, model: type[_Model]) -> dict[str, _Model]:
    items: dict[str, _Model] = {}
    folder = resources.files(__name__) / kind
    for entry in sorted(folder.iterdir(), key=lambda e: e.name):
        if not entry.name.endswith(".yaml"):
            continue
        data = yaml.safe_load(entry.read_text(encoding="utf-8"))
        try:
            item = model.model_validate(data)
        except ValueError as exc:
            raise CatalogError(f"{kind}/{entry.name}: {exc}") from exc
        if f"{item.id}.yaml" != entry.name:  # type: ignore[attr-defined]
            raise CatalogError(f"{kind}/{entry.name}: id must match the file name")
        items[item.id] = item  # type: ignore[attr-defined]
    return items


@cache
def parts() -> dict[str, Part]:
    return _load("parts", Part)  # type: ignore[return-value]


@cache
def boards() -> dict[str, Board]:
    return _load("boards", Board)  # type: ignore[return-value]


def _lookup(kind: str, key: str, table: dict[str, _Model]) -> _Model:
    if key in table:
        return table[key]
    close = [k for k in table if key.lower() in k or k in key.lower()]
    hint = f" Did you mean {close}?" if close else f" Known {kind}s: {sorted(table)}"
    raise CatalogError(f"Unknown {kind} {key!r}.{hint}")


def get_part(part_id: str) -> Part:
    return _lookup("part", part_id, parts())  # type: ignore[return-value]


def get_board(board_id: str) -> Board:
    return _lookup("board", board_id, boards())  # type: ignore[return-value]
