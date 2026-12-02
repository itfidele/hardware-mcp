# Your first device with HardwareMCP

Read a simulated temperature, turn on an LED, and decide whether an assistant may switch a relay. Everything in this walkthrough runs on a fake device called `mock`. You can complete the first two steps with just Python and the project files.

[Project overview](../README.md) · [Connect a client](#3-connect-claude-desktop) · [Troubleshooting](#troubleshooting)

## 1. Install the project

Use **Python 3.10 or newer**. Check your version with `python3 --version` on macOS or Linux, or `py -3 --version` in Windows Command Prompt. [Download Python](https://www.python.org/downloads/)

If you already downloaded the project, open a terminal in the folder containing `pyproject.toml`. You can also choose **Code → Download ZIP** on the project’s GitHub page and unzip it, or get a copy with Git.

```bash
git clone https://github.com/itfidele/hardware-mcp.git
cd hardware-mcp
```

Create a virtual environment to keep the project's Python packages together. Run the block for your operating system.

**macOS or Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

**Windows Command Prompt** (open `cmd.exe`)

```bat
py -3 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -e .
```

Keep this terminal open for the remaining commands. Run `hardware-mcp --version` to check the installation.

## 2. Read your first sensor

```bash
hardware-mcp check -c examples/mock.yaml --read
```

Look for `[ok]   mock (MockDevice): 6 channels`. A **channel** is one named thing on a device that you can read or control. The mock exposes these six.

| Sensors | Controls |
| --- | --- |
| `temp` in °C | `led` switches on or off |
| `humidity` in percent | `relay1` switches on or off |
| `button` reads 0 or 1 | `fan` takes a speed from 0 to 100 |

The command prints sample readings and exits. Temperature and humidity vary slightly with each read. The `rw` label marks channels that support both reading and writing. Your policy decides which of those operations an assistant may actually perform. [Mock configuration](../examples/mock.yaml)

## 3. Connect Claude Desktop

An MCP client is the app you interact with. In this example, Claude Desktop launches HardwareMCP on your computer and sends it tool calls. If you use Claude Code or MCP Inspector, follow its setup and then continue with the same device. [Other client setups](06-connect-clients.md)

1. Find the full paths to the installed command and the mock configuration. Run these lines in your activated terminal from step 1. Both work on macOS and Windows.

   ```shell
   python -c "from pathlib import Path; import shutil; print(Path(shutil.which('hardware-mcp')).as_posix())"
   python -c "from pathlib import Path; print(Path('examples/mock.yaml').resolve().as_posix())"
   ```

2. Open Claude Desktop once, then open its `claude_desktop_config.json` in a text editor. On macOS it lives in `~/Library/Application Support/Claude/`. On Windows, paste `%APPDATA%\Claude` into the File Explorer address bar. Create the file there if needed.

3. Use the JSON below, replacing the two uppercase placeholders with your printed paths. The first path runs the server and the second selects the devices and rules. If the file already has an `mcpServers` object, add just the `"hardware"` entry inside it and preserve the other entries.

   ```json
   {
     "mcpServers": {
       "hardware": {
         "command": "PASTE_THE_FIRST_PATH_HERE",
         "args": ["serve", "--config", "PASTE_THE_SECOND_PATH_HERE"]
       }
     }
   }
   ```

4. Save the file, fully quit Claude Desktop, and reopen it. The app starts the server for you. [MCP host setup reference](https://py.sdk.modelcontextprotocol.io/get-started/real-host/)

## 4. Try three requests

Start a chat with the hardware tools enabled. These prompts use the mock device in one running server session.

| Ask the assistant | What to look for |
| --- | --- |
| “List the devices you can use. Read the temperature on mock.” | The assistant finds `mock` and reports the value of `temp` in °C. |
| “Turn on the LED on mock, then read it back.” | The read returns `1`. The mock policy allows this write directly. |
| “Turn on relay1 on mock.” | In a client that supports approval forms, HardwareMCP asks permission. Decline, then ask “Read relay1.” A fresh mock still returns `0`. |

Ask for the relay again. This time select **approve** in the form and submit it. Read `relay1` again to see `1`. In a client without approval-form support, the relay command stops before the write. The sensor and LED exercises still work.

To see why the LED and relay behave differently, ask “Show me the hardware policy.” The rules in the YAML are checked from top to bottom. The first matching rule wins. The LED rule permits the write, and the rule for all other writes requires confirmation. [Permission rules](04-permissions.md)

## 5. Check the audit log

After the LED write, open `examples/audit.jsonl` in your editor. Each line is a separate JSON record. The path is relative to the selected configuration file, so this demo places its log next to `examples/mock.yaml`.

Find the LED record with `"channel": "led"` and `"outcome": "ok"`. If you ran both relay requests with an approval form, look for a `declined` relay entry followed by an `ok` entry. Ordinary allowed sensor reads do not create log entries.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| The shell cannot find `hardware-mcp` | Reopen the project folder and run the activation line from step 1 in the same terminal. If needed, rerun `python -m pip install -e .`. |
| `Config file not found` | Run the check from the folder containing `examples/`, or pass the full path to `examples/mock.yaml` after `-c`. |
| The assistant cannot find the hardware tools | Check both paths in the client JSON, then fully quit and reopen the app. Check `mcp-server-hardware.log` in `~/Library/Logs/Claude/` on macOS or `%APPDATA%\Claude\logs\` on Windows. |
| The LED is off again after a restart | The mock holds its state in memory. A new server process starts with its LED and relay off. |

## Choose your next device

- **Try serial communication without a board.** Run `hardware-mcp sim` in one terminal. In a second terminal, open the project folder, activate the same environment, and run `hardware-mcp check -c examples/simulator.yaml --read`. Stop the simulator with Ctrl+C. [Simulator configuration](../examples/simulator.yaml)
- **Connect an ESP32 over USB.** The reference firmware exposes chip temperature, a button, uptime, an LED, and a relay. Start by reading the board before trying an output. [ESP32 setup](03-esp32-firmware.md)
- **Connect a Home Assistant device.** List the entity IDs you want to expose, such as `sensor.office_temperature`, and give the server your Home Assistant token through the `HA_TOKEN` environment variable. [Home Assistant setup](05-home-assistant.md)
