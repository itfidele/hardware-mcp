"""Run the REAL ESP32 firmware (compiled for the desktop) against SerialDevice.

Proves firmware/esp32/src/main.cpp and the Python host agree on the protocol,
without a board. Skips if g++ is missing or ArduinoJson can't be fetched.
"""

import shutil
import socketserver
import subprocess
import threading
from pathlib import Path

import pytest

from hardware_mcp.devices import DeviceError
from hardware_mcp.devices.serial_device import SerialDevice

HOST_DIR = Path(__file__).parent.parent / "firmware" / "esp32" / "test" / "host"
BINARY = HOST_DIR / "fw_host"


@pytest.fixture(scope="module")
def firmware_binary():
    if not shutil.which("g++") and not shutil.which("c++"):
        pytest.skip("no C++ compiler")
    r = subprocess.run(["bash", str(HOST_DIR / "build.sh")], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"firmware host build failed: {r.stderr[-500:]}")
    return BINARY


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
