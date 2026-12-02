"""Custom parts, your own catalog folders, project files and ESPHome generation."""

import os
import re
import shutil
import stat
import subprocess

import pytest
import yaml

from hardware_mcp import catalog
from hardware_mcp.catalog import CatalogError
from hardware_mcp.cli import main
from hardware_mcp.esphome_gen import ESPHomeError, esphome_config, write_secrets_template
from hardware_mcp.planner import plan_project
from hardware_mcp.project import build_catalog, load_project

S3 = "esp32-s3-devkitc-1"
ADS1115 = {  # an ADC that isn't in the catalog, described from its datasheet
    "id": "ads1115",
    "name": "TI ADS1115 16-bit ADC",
    "category": "other",
    "interface": "i2c",
    "connector": "qwiic",
    "i2c": {"addresses": [0x48, 0x49, 0x4A, 0x4B], "address_select": "ADDR pin"},
    "power": {"rail": "3v3", "max_current_ma": 1},
    "channels": [{"name": "a0", "kind": "sensor", "unit": "V", "range": [0, 3.3]}],
}


# -- custom parts and folders -----------------------------------------------------------


def test_custom_part_is_planned_and_flagged():
    cat = build_catalog(custom_parts=[ADS1115])
    plan = plan_project(S3, ["ads1115", "sht4x"], cat)
    assert plan["errors"] == []
    assert {"part": "ads1115", "address": "0x48"} in plan["i2c"]["devices"]
    assert any("not the built-in one: ads1115" in w for w in plan["warnings"])


def test_custom_part_cannot_shadow_a_catalog_part():
    with pytest.raises(CatalogError, match="already in the catalog"):
        build_catalog(custom_parts=[{**ADS1115, "id": "sht4x"}])


def test_invalid_custom_part_explains_why():
    with pytest.raises(CatalogError, match="invalid custom part"):
        build_catalog(custom_parts=[{**ADS1115, "interface": "can-bus"}])


def test_own_catalog_folder(tmp_path):
    (tmp_path / "parts").mkdir()
    (tmp_path / "parts" / "ads1115.yaml").write_text(yaml.safe_dump(ADS1115))
    cat = catalog.builtin().with_dirs([tmp_path])
    assert cat.get_part("ads1115").name.startswith("TI ADS1115")
    assert cat.source("part", "ads1115") == str(tmp_path)
    assert cat.source("part", "sht4x") == "built-in"
    with pytest.raises(CatalogError, match="parts/ or boards/"):
        catalog.builtin().with_dirs([tmp_path / "parts"])


def test_project_file(tmp_path):
    (tmp_path / "catalog" / "parts").mkdir(parents=True)
    (tmp_path / "catalog" / "parts" / "ads1115.yaml").write_text(yaml.safe_dump(ADS1115))
    (tmp_path / "greenhouse.yaml").write_text(
        yaml.safe_dump(
            {"board": S3, "parts": ["ads1115", "sht4x", "relay"], "catalog_dirs": ["./catalog"]}
        )
    )
    proj = load_project(tmp_path / "greenhouse.yaml")
    assert proj.name == "greenhouse" and proj.parts == ["ads1115", "sht4x", "relay"]
    assert plan_project(proj.board, proj.parts, proj.catalog)["errors"] == []
    (tmp_path / "bad.yaml").write_text("board: x\nparts: [a]\nboards: oops\n")
    with pytest.raises(CatalogError, match="unknown keys"):
        load_project(tmp_path / "bad.yaml")


def test_new_part_template_must_be_filled_in(tmp_path, capsys):
    folder = tmp_path / "catalog"
    assert main(["new-part", "my-sensor", "--interface", "i2c", "--dir", str(folder)]) == 0
    with pytest.raises(CatalogError, match="my-sensor.yaml"):
        catalog.builtin().with_dirs([folder])  # TODOs fail validation until replaced
    assert main(["new-part", "my-sensor", "--interface", "i2c", "--dir", str(folder)]) == 2


@pytest.mark.parametrize("interface", ["i2c", "uart", "onewire", "digital", "analog", "pwm"])
def test_new_part_templates_are_valid_once_filled(tmp_path, interface):
    from hardware_mcp.cli import _part_template

    text = _part_template("x-part", interface)
    filled = (
        text.replace("[TODO]", "[0x50]")
        .replace("[TODO, TODO]", "[0, 1]")
        .replace("baud: TODO", "baud: 9600")
        .replace("rail: TODO", "rail: 3v3")
        .replace("max_current_ma: TODO", "max_current_ma: 5")
        .replace("TODO", "x")
    )
    catalog.Part.model_validate(yaml.safe_load(filled))


# -- ESPHome ------------------------------------------------------------------------------


@pytest.mark.parametrize("part", sorted(catalog.parts().values(), key=lambda p: p.id), ids=str)
def test_esphome_snippets_only_use_what_the_part_has(part):
    if not part.esphome:
        return
    text = yaml.safe_dump(part.esphome)
    for label in re.findall(r"\{pin:([^}]+)\}", text):
        assert label in {s.pin for s in part.signals}, f"{part.id}: no pin {label}"
    if "{address}" in text:
        assert part.i2c is not None
    if "{uart_id}" in text:
        assert part.interface == "uart"


def generate(parts, board=S3, cat=None, name="test-device"):
    cat = cat or catalog.builtin()
    return esphome_config(plan_project(board, parts, cat), cat, name)


def test_esphome_config_contents():
    out = generate(["bme280", "bme280", "ld2410", "relay", "xm125"])
    doc = yaml.load(out["yaml"], Loader=_SecretLoader)
    assert doc["esp32"]["board"] == S3
    assert doc["wifi"]["ssid"] == "!secret wifi_ssid"
    assert [s.get("address") for s in doc["sensor"] if s["platform"] == "bme280_i2c"] == [
        0x77,
        0x76,
    ]
    assert doc["uart"][0]["baud_rate"] == 256000
    assert doc["switch"][0]["restore_mode"] == "ALWAYS_OFF"
    assert out["unsupported_parts"] == ["xm125"]
    assert "0x76" in out["yaml"], "addresses are written in hex"


def test_esphome_refuses_a_plan_with_errors():
    with pytest.raises(ESPHomeError, match="Fix the plan"):
        generate(["sht4x", "sht4x"])


def test_secrets_template(tmp_path):
    path = write_secrets_template(tmp_path)
    assert path is not None and stat.S_IMODE(path.stat().st_mode) == 0o600
    data = yaml.safe_load(path.read_text())
    assert data["wifi_ssid"] == "CHANGE_ME" and len(data["api_encryption_key"]) == 44
    assert write_secrets_template(tmp_path) is None, "never overwrites"


def test_cli_esphome(tmp_path, capsys):
    out = tmp_path / "dev.yaml"
    assert main(["esphome", "--board", S3, "sht4x", "hcsr501", "-o", str(out)]) == 0
    assert "platform: sht4x" in out.read_text()
    assert main(["esphome", "--board", S3, "sht4x", "sht4x"]) == 2


ESPHOME = os.environ.get("HARDWARE_MCP_ESPHOME") or shutil.which("esphome")


@pytest.mark.skipif(not ESPHOME, reason="ESPHome not installed (set HARDWARE_MCP_ESPHOME)")
@pytest.mark.parametrize(
    "board,parts",
    [
        (S3, sorted(p.id for p in catalog.parts().values() if p.esphome)),
        ("esp32-devkitc", ["bme280", "bme280", "ld2410", "ds18b20", "relay", "soil-moisture"]),
    ],
    ids=["s3-every-esphome-part", "classic-mix"],
)
def test_generated_config_passes_esphome_validation(tmp_path, board, parts):
    (tmp_path / "device.yaml").write_text(generate(parts, board)["yaml"])
    write_secrets_template(tmp_path)
    r = subprocess.run(
        [ESPHOME, "config", "device.yaml"], cwd=tmp_path, capture_output=True, text=True
    )
    assert "Configuration is valid" in r.stdout + r.stderr, (r.stdout + r.stderr)[-2000:]


class _SecretLoader(yaml.SafeLoader):
    pass


_SecretLoader.add_constructor("!secret", lambda loader, node: f"!secret {node.value}")
