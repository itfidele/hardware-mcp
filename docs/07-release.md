# 7 · Release & launch

**Goal:** publish v0.1.0, get the first users and contributors, and make the repo easy to find.

## Pre-release checklist

- [ ] Phases 3 and 6 are done (real board tested, client matrix filled in)
- [ ] `pytest` and `ruff` are green in CI
- [ ] README has the demo GIF, a photo of the hardware and the quickstart; a fresh clone works in under 5 minutes
- [ ] The name is checked: the `hardware-mcp` name is free on PyPI and GitHub (rename it if not)
- [x] The repo URL in `pyproject.toml` and the README is the real one
- [ ] `CHANGELOG.md` has a 0.1.0 entry
- [ ] SECURITY.md has been reviewed
- [ ] Run `python scripts/check_public_safety.py --commits HEAD` and resolve blocking findings. Email findings are warnings unless [strict email checks](../SECURITY.md#keeping-secrets-and-personal-data-out-of-the-repository) are enabled.

## Publish to PyPI

```bash
pip install build twine
python -m build                      # dist/*.whl and *.tar.gz
twine check dist/*
twine upload --repository testpypi dist/*   # dry run
pip install -i https://test.pypi.org/simple/ hardware-mcp   # in a clean venv
twine upload dist/*
```

### Automated release (recommended)

`.github/workflows/release.yml` runs when you push a `v*` tag. It runs the public-safety scan, builds the package and the firmware, publishes to PyPI with **trusted publishing** (no API token stored anywhere), and creates a GitHub release with the wheel, sdist and firmware `.bin` files attached.

One-time setup:

1. On PyPI, add a *pending trusted publisher* for `hardware-mcp`: your GitHub owner and repository, workflow `release.yml`, environment `pypi`.
2. In the GitHub repo: Settings → Environments → create `pypi`. Add yourself as a required reviewer if you want to approve each upload.

Then, for each release:

```bash
# set __version__ in src/hardware_mcp/__init__.py and date the CHANGELOG entry, then:
git tag v0.1.0 && git push origin v0.1.0
```

The workflow refuses a tag that doesn't match `__version__`. The manual steps above are still useful for a TestPyPI dry run.

After publishing, users can run it with no clone at all:

```bash
uvx hardware-mcp serve -c hardware-mcp.yaml
```

## Firmware release

Attach the prebuilt `.bin` files to the GitHub release:

```bash
cd firmware/esp32 && pio run -e esp32dev -e esp32-s3
# .pio/build/esp32dev/firmware.bin, .pio/build/esp32-s3/firmware.bin
```

Task 7.2 is a browser flasher using ESP Web Tools, so people can flash the board from the README with no PlatformIO install.

## Launch

1. **The demo video (60 s)**: you say "it's hot in here", Claude reads the temperature, asks to turn on the fan, you approve on screen, and the real fan spins. That one clip is the launch.
2. Post it with the repo link on: Hacker News (Show HN), r/esp32, r/homeassistant, r/ClaudeAI, r/LocalLLaMA, the Home Assistant community forum, X/LinkedIn (tag MCP), and the MCP servers registry or awesome-mcp-servers lists.
3. GitHub topics: `mcp`, `model-context-protocol`, `esp32`, `home-assistant`, `iot`, `ai-agents`, `claude`.
4. Open 5–10 `good first issue`s from the task lists in these docs (MicroPython port, DHT22 channel, MQTT backend and so on).

## Tasks

- [x] **7.1** `.github/workflows/release.yml`: build, then publish to PyPI with trusted publishing, and attach firmware binaries. Needs the one-time setup above.
- [ ] **7.2** ESP Web Tools flasher page (GitHub Pages).
- [ ] **7.3** Submit to the MCP server registries and lists.
- [ ] **7.4** Docs site (MkDocs Material), built from `docs/`.
