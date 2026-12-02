"""Run the REAL ESP32 firmware (compiled for the desktop) against SerialDevice.

Proves firmware/esp32/src/main.cpp and the Python host agree on the protocol,
without a board. Skips if g++ is missing or ArduinoJson can't be fetched.
"""

import json
import shutil
import socketserver
import subprocess
import threading
import time
from pathlib import Path

import pytest

from hardware_mcp.devices import DeviceError
from hardware_mcp.devices.serial_device import SerialDevice

HOST_DIR = Path(__file__).parent.parent / "firmware" / "esp32" / "test" / "host"
BINARY = HOST_DIR / "fw_host"


def _build(name: str, *flags: str) -> Path:
    if not shutil.which("g++") and not shutil.which("c++"):
        pytest.skip("no C++ compiler")
    r = subprocess.run(
        ["bash", str(HOST_DIR / "build.sh"), name, *flags], capture_output=True, text=True
    )
    if r.returncode != 0:
        pytest.skip(f"firmware host build failed: {r.stderr[-500:]}")
    return HOST_DIR / name


@pytest.fixture(scope="module")
def firmware_binary():
    return _build(BINARY.name)


@pytest.fixture(scope="module")
def firmware_binary_active_high():
    return _build("fw_host_active_high", "-DRELAY_ACTIVE_LOW=0")


def run_firmware(binary: Path, *requests: dict) -> tuple[list[dict], list[str]]:
    """Feed requests on stdin. Returns (JSON replies, relay pin levels in order)."""
    stdin = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in requests)
    r = subprocess.run([str(binary)], input=stdin, capture_output=True, text=True, timeout=10)
    replies = [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]
    relay_pin = [line.split("=")[1] for line in r.stderr.splitlines() if line.startswith("PIN 26=")]
    return replies, relay_pin


@pytest.fixture
def firmware_port(firmware_binary):
    """TCP port bridged to a running firmware process (stdin/stdout = Serial)."""

    class Bridge(socketserver.StreamRequestHandler):
        def handle(self):
            proc = subprocess.Popen(
                [str(firmware_binary)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
            )

            def pump_out():
                for line in proc.stdout:
                    try:
                        self.wfile.write(line)
                    except OSError:
                        break

            t = threading.Thread(target=pump_out, daemon=True)
            t.start()
            try:
                for line in self.rfile:
                    proc.stdin.write(line)
            finally:
                proc.stdin.close()
                proc.wait(timeout=5)

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Bridge)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_real_firmware_speaks_protocol(firmware_port):
    dev = SerialDevice("fw", url=f"socket://127.0.0.1:{firmware_port}", timeout=3)
    try:
        assert dev.ping()
        chans = {c.name: c for c in dev.describe()}
        assert {"chip_temp", "button", "uptime", "led", "relay1"} == set(chans)
        assert chans["relay1"].writable and not chans["chip_temp"].writable
        assert isinstance(dev.read("chip_temp"), float)
        assert dev.read("button") == 0
        assert dev.write("relay1", "on") == 1
        assert dev.read("relay1") == 1
        assert dev.write("led", True) == 1
        for channel, value, msg in [
            ("chip_temp", 1, "read-only"),
            ("nope", 1, "unknown channel"),
            ("led", 7, "on/off"),
        ]:
            with pytest.raises(DeviceError, match=msg):
                dev.write(channel, value)
    finally:
        dev.close()


def test_oversized_line_gets_an_error_not_silence(firmware_port):
    dev = SerialDevice("fw", url=f"socket://127.0.0.1:{firmware_port}", timeout=3)
    try:
        start = time.monotonic()
        with pytest.raises(DeviceError, match="line too long"):
            dev.write("led", "x" * 600)
        assert time.monotonic() - start < 1, "should be an immediate error, not a timeout"
        assert dev.ping()  # the firmware recovers for the next request
    finally:
        dev.close()


ON, OFF = (
    {"id": 1, "op": "write", "channel": "relay1", "value": 1},
    {
        "id": 2,
        "op": "write",
        "channel": "relay1",
        "value": 0,
    },
)


def test_relay_active_low_by_default(firmware_binary):
    # Optocoupler relay modules energize when IN is LOW: boot must drive it HIGH.
    replies, pin = run_firmware(firmware_binary, ON, OFF)
    assert pin == ["1", "0", "1"]  # boot: released, on: LOW, off: HIGH
    assert [r["value"] for r in replies] == [1, 0]  # the agent still sees 1 = on


def test_relay_active_high_build(firmware_binary_active_high):
    replies, pin = run_firmware(firmware_binary_active_high, ON, OFF)
    assert pin == ["0", "1", "0"]
    assert [r["value"] for r in replies] == [1, 0]


@pytest.fixture(scope="module")
def firmware_binary_rgb_led():
    return _build("fw_host_rgb", "-DLED_RGB_PIN=48")


def test_rgb_led_board(firmware_binary_rgb_led):
    # Boards like the ESP32-S3-DevKitC-1 have an addressable RGB LED instead of a plain one.
    stdin = "".join(
        json.dumps({"id": i, "op": "write", "channel": "led", "value": v}) + "\n"
        for i, v in [(1, 1), (2, 0)]
    )
    r = subprocess.run(
        [str(firmware_binary_rgb_led)], input=stdin, capture_output=True, text=True, timeout=10
    )
    rgb = [line for line in r.stderr.splitlines() if line.startswith("RGB 48=")]
    assert rgb == ["RGB 48=0,0,0", "RGB 48=32,32,32", "RGB 48=0,0,0"]  # off at boot, on, off
    assert "PIN 2=" not in r.stderr  # the plain-LED pin is left alone
