# Changelog

The version number is in `pyvecx/__init__.py`.

## 1.2.1 - 2026-12-23

- Fixed: *Mine Storm* and *Mine Storm II* flickered and made strange sounds for
  a few seconds after a fireball mine was hit while it was still growing. This
  is a bug in the games, triggered by the value of unused memory

## 1.2.0 - 2026-12-23

- Overlays are also found by title: `armorattack.png` belongs with
  `Armor_Attack.bin`, and `star_ship.png` with `Star Ship (1982).vec`
- PNG overlays with dark colours keep the picture visible, and their artwork is
  a bit brighter

## 1.1.0 - 2026-12-23

- Light pen, with the left mouse button (*Art Master*, *Melody Master*,
  *Animaction* and *Engine Analyzer*)
- Fixed: many games flickered or lost lines, because frames that take longer
  than 1/33 second were cut in two
- Fixed: *Battle Earth Terror Hazard*, *Ronen's Game Cart* and *Vectrexians*
  crashed on undocumented 6809 instructions
- Fixed: *Animaction* crashed because its extra memory was missing
- The time in the title bar is now per 1/50 second, whatever the game

## 1.0.0 - 2026-12-23

First complete version.

- 6809 CPU, 6522 VIA, electron beam and AY-3-8912 sound
- Cartridges up to 64 KB, with bank switching
- Afterglow, glow and colour overlays
- Keyboard and gamepads, for two players
- Menu with game selection and settings
- English and Dutch, English by default
- Full screen
- Debugger with breakpoints, watches and a disassembler
- License: GPL-3.0-or-later
