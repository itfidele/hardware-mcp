"""Parts catalog, board profiles and the pin planner (no hardware needed)."""

import re

import pytest

from hardware_mcp import catalog
from hardware_mcp.cli import main
from hardware_mcp.planner import plan_project

S3 = "esp32-s3-devkitc-1"
CLASSIC = "esp32-devkitc"


# -- catalog data ------------------------------------------------------------------


def test_catalog_loads_and_ids_are_unique():
    assert len(catalog.parts()) >= 15
    assert {S3, CLASSIC} <= set(catalog.boards())


@pytest.mark.parametrize("part", sorted(catalog.parts().values(), key=lambda p: p.id), ids=str)
def test_part_conventions(part):
    if part.i2c:
        assert all(0x08 <= a <= 0x77 for a in part.i2c.addresses), "7-bit, non-reserved"
    if part.connector == "qwiic":
        assert part.power.rail == "3v3", "Qwiic / STEMMA QT is a 3.3 V connector"
    for lib in part.libraries:
        assert re.fullmatch(r"[\w.-]+/[\w .-]+", lib), f"PlatformIO id owner/name: {lib}"
    for ch in part.channels:
        if ch.range:
            assert ch.range[0] < ch.range[1]
    assert not part.verified or part.notes, "verified parts should say how they were tested"


@pytest.mark.parametrize("board", sorted(catalog.boards().values(), key=lambda b: b.id), ids=str)
def test_board_conventions(board):
    assert board.i2c.sda not in board.reserved and board.i2c.scl not in board.reserved
    assert set(board.input_only) <= set(board.gpio)
    assert set(board.reserved) <= set(board.gpio)
    assert len(board.gpio) == len(set(board.gpio)), "no duplicate pins"


def test_unknown_part_suggests_close_matches():
    with pytest.raises(catalog.CatalogError, match="Did you mean"):
        catalog.get_part("ld24")


# -- planner ----------------------------------------------------------------------


def assigned(plan):
    return [p["gpio"] for p in plan["pins"]]


def test_mixed_project_on_s3_is_safe():
    parts = ["sht4x", "bme280", "xm125", "ld2410", "mr60bha1", "ds18b20", "soil-moisture", "relay"]
    plan = plan_project(S3, parts)
    board = catalog.get_board(S3)
    gpios = assigned(plan)
    assert plan["errors"] == []
    assert len(gpios) == len(set(gpios)), "each pin used once"
    assert not set(gpios) & set(board.reserved), "never a reserved pin"
    soil = next(p for p in plan["pins"] if p["use"] == "soil-moisture AOUT")
    assert soil["gpio"] in board.adc1, "analog needs ADC1 (ADC2 stops with Wi-Fi)"
    assert "4.7 kΩ resistor" in plan["extra_components"][0]
    assert "board → sht4x → bme280 → xm125" in plan["wiring_guide"]


def test_outputs_never_on_input_only_pins():
    plan = plan_project(CLASSIC, ["relay", "relay", "relay", "hcsr04", "hcsr501"])
    board = catalog.get_board(CLASSIC)
    for wired in plan["wired_parts"]:
        for c in wired["connections"]:
            if c["role"] in ("digital_out", "uart_tx", "onewire", "pwm_out"):
                assert c["gpio"] not in board.input_only


def test_second_device_moves_to_its_alternate_address():
    plan = plan_project(S3, ["bme280", "bme280"])
    assert [d["address"] for d in plan["i2c"]["devices"]] == ["0x77", "0x76"]
    assert "ADR jumper" in plan["i2c"]["devices"][1]["set_address"]
    assert "Change its address first" in plan["wiring_guide"]


def test_address_clash_is_an_error_with_a_way_out():
    plan = plan_project(S3, ["sht4x", "sht4x"])
    assert any("multiplexer" in e for e in plan["errors"])


def test_too_many_uart_parts():
    plan = plan_project(S3, ["ld2410", "mr60bha1", "mr60fda1"])
    assert any("UART" in e for e in plan["errors"])


def test_5v_signal_needs_level_shifting():
    plan = plan_project(S3, ["hcsr04"])
    assert any("would damage" in w for w in plan["warnings"])
    assert any("divider" in e for e in plan["extra_components"])


def test_power_budget():
    plan = plan_project(S3, ["scd40", "scd40"])  # address clash aside, 410 mA on 3V3
    assert any("3V3 rail" in w for w in plan["warnings"])


def test_running_out_of_pins_is_an_error():
    plan = plan_project(S3, ["soil-moisture"] * 12)  # more analog parts than ADC1 pins
    assert any("no free pin" in e for e in plan["errors"])


# -- CLI ---------------------------------------------------------------------------


def test_cli_parts_and_plan(capsys):
    assert main(["parts", "60 GHz"]) == 0
    out = capsys.readouterr().out
    assert "xm125" in out and "mr60bha1" in out and "ld2410" not in out
    assert main(["plan", "--board", S3, "sht4x", "ld2410"]) == 0
    assert "# Wiring guide" in capsys.readouterr().out
    assert main(["plan", "--board", "nope", "sht4x"]) == 2
