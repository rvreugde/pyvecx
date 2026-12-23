# PyVecx

A [Vectrex](https://en.wikipedia.org/wiki/Vectrex) emulator written in Python.

![The menu and two moments from Mine Storm](docs/screenshot.png)

## Features

- Complete 6809 CPU, 6522 VIA and AY-3-8912 sound chip
- Electron beam with the delays of the analog circuits, afterglow and glow
- Colour overlays that you can design yourself
- Keyboard and analog gamepads, for one or two players
- Light pen, with the mouse
- Cartridges up to 64 KB (with bank switching)
- Menu in English and Dutch, full screen
- Debugger with breakpoints, watches and a disassembler

## Installation

You need Python 3 with `pygame-ce` and `numpy`. Without `numpy` everything
works except the sound.

```bash
python3 -m venv .venv
.venv/bin/pip install pygame-ce numpy
```

PyVecx also needs the system ROM of the Vectrex, which is not included. Save it
as `rom.dat` (8192 bytes) next to `play.py`. The
[vecx repository](https://github.com/jhawthorn/vecx) contains a copy:

```bash
curl -fL -o rom.dat https://raw.githubusercontent.com/jhawthorn/vecx/master/rom.dat
```

## Playing

```bash
.venv/bin/python play.py                    # shows the menu
.venv/bin/python play.py roms/release.bin   # starts a game right away
```

Mine Storm is built into the system ROM. *Karl Quappe* and *Release*, two public
domain games by Malban, are [included](roms/README.md). Put other games (`.vec`,
`.bin` or `.gam`) in the `roms` folder and they show up in the menu.

| Key | Function |
|---|---|
| Arrow keys | Joystick |
| `1` `2` `3` `4`, or `A` `S` `D` `F` (`Q` `S` `D` `F` on AZERTY) | Buttons 1 to 4 |
| `Esc` | Menu |
| `Alt+Enter` | Full screen |
| `P` / `R` | Pause / reset |
| `M`, `+`, `-` | Sound on or off, volume |
| `O` / `G` | Overlay / glow on or off |
| `F12` | Debugger |
| Left mouse button | Light pen, for example in *Art Master* (hold it for a moment) |

| Gamepad (Xbox names) | Function |
|---|---|
| Left stick or d-pad | Joystick |
| `Y` `X` `B` `A` | Buttons 1 to 4, change with `--pad` |
| START / BACK | Pause / menu |

Run `play.py --help` for all options. The language and other settings are in
the menu, and are kept in `~/.config/pyvecx/settings.json`.

## Overlays

For `game.vec`, PyVecx looks for `overlays/game.png` or `overlays/game.json`.
Case, spaces, underscores and additions such as `(1982)` do not matter. Images
of the original overlays are not included; there is a
[collection](https://github.com/raphkoster/vectrex-overlays) on GitHub.

A JSON overlay is a list of coloured shapes, with sizes in percent of the
screen:

```json
{"name": "My overlay",
 "shapes": [
   {"type": "rect", "box": [0, 0, 100, 15], "color": "#ffc23d"},
   {"type": "ellipse", "box": [20, 26, 60, 48], "color": "#38b6ff"}
 ]}
```

All options are described at the top of `pyvecx/overlay.py`.

## Debugger

`F12` opens a panel with registers, code, memory, VIA and beam.

| Key | Function |
|---|---|
| `F5` | Continue or stop |
| `F11` or `F7` | Run one instruction |
| `F10` | Step over a subroutine |
| `Shift+F11` | Run to the end of the subroutine |
| `F8` | Run to the next frame |
| `F9`, or click a line | Breakpoint on or off |
| `G` / `M` | Go to code / memory at an address |
| `B` / `W` | Breakpoint / stop when an address is written to |

Addresses are hexadecimal (`C825`) or a name (`Vec_Loop_Count`, `Wait_Recal`).

## Development

```text
play.py      window, input and main loop
pyvecx/      the emulator, menu and debugger
tests/       unit tests:         .venv/bin/python -m unittest
tools/       speed measurements: .venv/bin/python tools/bench_vectrex.py
```

To add a language, extend `LANGUAGES` and `TRANSLATIONS` in `pyvecx/i18n.py`.
The tests check that no text is missing.

Changes are listed in [CHANGELOG.md](CHANGELOG.md).

### Known limitations

- Of the cartridges with extra hardware, only *Animaction* is supported.
- The 3D Imager is not emulated.

## License

Copyright (C) 2026 Raf van de Vreugde

PyVecx is free software: you can redistribute it and/or modify it under the
terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version. It comes without any warranty. See [LICENSE](LICENSE) for the full
text.

The system ROM and the games are not covered by this license; they have their
own terms.

## Credits

PyVecx is an independent project. During development the emulator was compared
with [vecx](https://github.com/jhawthorn/vecx). The analog delays are based on
[Vide](https://github.com/malbanGit/Vide) by Malban, and the names in the
debugger on `VECTREX.I` by Bruce Tomlin.
