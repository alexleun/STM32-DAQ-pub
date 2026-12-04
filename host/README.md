# STM32-DAQ host application

Windows host software for the STM32-DAQ board: a PySide6 window for bench and
site use, and a command-line interface for scripts and diagnostics.

![Host application](../docs/images/host-app.png)

```bat
python -m pip install -e "host[gui]"
daq ui
```

- `stm32daq/` — core (stdlib only), CLI, simulator, and the Qt window
- `packaging/` — PyInstaller specs and the portable release build
- `tests/` — protocol, recorder, simulator, CLI and offscreen GUI tests

The user manual is [../docs/HOST_APP.md](../docs/HOST_APP.md). Install the
`[gui]` extra only if you want the window; the CLI and tests run without Qt.

```bat
python -m pytest
python packaging\build.py
```
