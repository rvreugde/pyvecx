# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""The menu of PyVecx, drawn with lines in the style of the Vectrex.

This module knows nothing about pygame: it takes commands ("up", "down",
"left", "right", "ok", "back") and returns lines in the beam's screen
coordinates, so the menu gets the same glow and overlay as a game.
"""
import unicodedata

from pyvecx import __version__
from pyvecx.i18n import LANGUAGES, N_, _

# Letters on a grid 4 wide and 6 high; each pair of digits is a point x y
GLYPHS = {
    "A": "00 04 26 44 40|02 42", "B": "00 06 36 45 44 33 03|33 42 41 30 00",
    "C": "46 06 00 40", "D": "00 06 26 44 42 20 00",
    "E": "46 06 00 40|03 33", "F": "46 06 00|03 33",
    "G": "45 46 06 00 40 43 23", "H": "00 06|40 46|03 43",
    "I": "06 46|26 20|00 40", "J": "46 41 30 10 01", "K": "00 06|46 03 40",
    "L": "06 00 40", "M": "00 06 23 46 40", "N": "00 06 40 46",
    "O": "00 06 46 40 00", "P": "00 06 46 43 03",
    "Q": "00 06 46 42 20 00|22 40", "R": "00 06 46 43 03|13 40",
    "S": "45 36 16 05 04 13 33 42 41 30 10 01", "T": "06 46|26 20",
    "U": "06 00 40 46", "V": "06 20 46", "W": "06 00 23 40 46",
    "X": "00 46|06 40", "Y": "06 23 46|23 20", "Z": "06 46 00 40",
    "0": "00 06 46 40 00 46", "1": "15 26 20|10 30", "2": "06 46 43 03 00 40",
    "3": "06 46 40 00|13 43", "4": "06 03 43|46 40", "5": "46 06 03 43 40 00",
    "6": "46 06 00 40 43 03", "7": "06 46 20", "8": "00 06 46 40 00|03 43",
    "9": "40 46 06 03 43", " ": "", "-": "13 33", "_": "00 40", ".": "20 21",
    ",": "10 21", "(": "36 24 22 30", ")": "16 24 22 10", "'": "26 24",
    "!": "26 22|20 21", "?": "05 16 36 45 44 23 22|20 21", ":": "21 22|24 25",
    "+": "13 33|24 22", "/": "00 46", "%": "00 46|05 15|31 41",
    ">": "05 33 01", "<": "45 13 41", "&": "40 05 16 25 01 10 42",
}
UNKNOWN = "00 06 46 40 00"

ADVANCE = 6                      # grid units per letter
LEFT, RIGHT = -13000, 13000      # text margins
UNIT = 200                       # size of normal text
TOP, STEP = 6500, 2300           # first line and line spacing
VISIBLE = 9                      # lines on screen at once
BRIGHT, NORMAL, DIM = 127, 70, 40


def width(text, unit=UNIT):
    return (len(text) * ADVANCE - 2) * unit if text else 0


def draw_text(text, x, y, unit=UNIT, z=NORMAL):
    """Lines for a text; (x, y) is the bottom left corner."""
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).upper()
    lines = []
    for char in plain:
        for stroke in GLYPHS.get(char, UNKNOWN).split("|"):
            points = [(x + int(p[0]) * unit, y + int(p[1]) * unit)
                      for p in stroke.split()]
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                lines.append((x0, y0, x1, y1, z))
        x += ADVANCE * unit
    return lines


def draw_centered(text, y, unit=UNIT, z=NORMAL):
    return draw_text(text, -width(text, unit) // 2, y, unit, z)


class Item:
    def __init__(self, label, action=None, value=None, adjust=None,
                 literal=False):
        self.label = label
        self.literal = literal           # a name, not to be translated
        self.action = action             # when selected
        self.value = value               # function that returns the value as text
        self.adjust = adjust             # on left (-1) and right (+1)


class Menu:
    """`app` provides the actions; see the class App in play.py."""

    def __init__(self, app):
        self.app = app
        self.message = ""
        self.stack = []                  # [title, items, selected] per page
        self.open()

    def open(self):
        """Start over at the main menu."""
        self.message = ""
        app = self.app
        items = []
        if app.playing:
            items.append(Item(N_("Continue"), app.resume))
        items.append(Item(N_("Choose a game"), self._games))
        items.append(Item(N_("Settings"), self._settings))
        items.append(Item(N_("Controls"), self._controls))
        if app.playing:
            items.append(Item(N_("Restart game"), app.restart))
            items.append(Item(N_("Debugger"), app.toggle_debugger,
                              lambda: _("open") if app.debugging else ""))
        items.append(Item(N_("Quit"), app.quit))
        self.stack = [["", items, 0]]

    def _push(self, title, items, selected=0):
        self.stack.append([title, items, selected])

    def _games(self):
        games = self.app.games()         # [(name, path)]
        items = [Item(name, lambda path=path: self._start(path), literal=True)
                 for name, path in games]
        paths = [path for name, path in games]
        current = self.app.cart
        self._push(N_("Choose a game"), items,
                   paths.index(current) if current in paths else 0)

    def _start(self, path):
        self.message = self.app.start(path) or ""

    def _settings(self):
        app, settings = self.app, self.app.settings

        def switch(label, key, invert=False):
            def toggle(direction=1):
                settings[key] = not settings[key]
                app.apply_settings()
            return Item(label, toggle, lambda: _("on") if settings[key] != invert
                        else _("off"), toggle)

        def language(direction=1):
            codes = list(LANGUAGES)
            index = codes.index(settings["language"]) + direction
            settings["language"] = codes[index % len(codes)]
            app.apply_settings()

        def volume(direction):
            settings["volume"] = max(0, min(100, settings["volume"]
                                            + 10 * direction))
            app.apply_settings()

        if app.has_sound:
            sound = [switch(N_("Sound"), "muted", invert=True),
                     Item(N_("Volume"), None, lambda: "%d%%" % settings["volume"],
                          volume)]
        else:
            sound = [Item(N_("Sound"), None, lambda: _("none"))]
        self._push(N_("Settings"), sound + [
            switch(N_("Colour overlay"), "overlay"), switch(N_("Glow"), "glow"),
            switch(N_("Full screen"), "fullscreen"),
            Item(N_("Language"), language,
                 lambda: LANGUAGES[settings["language"]], language)])

    def _controls(self):
        self._push(N_("Controls"), [Item(label, None, lambda text=text: _(text))
                                 for label, text in (
            (N_("Joystick"), N_("arrow keys")), (N_("Buttons 1-4"), "1 2 3 4"),
            (N_("Pause"), "P"), (N_("Reset"), "R"), (N_("Sound"), "M"),
            (N_("Volume"), "+ -"), (N_("Overlay"), "O"), (N_("Glow"), "G"),
            (N_("Fullscreen"), "Alt+Enter"), (N_("Debugger"), "F12"),
            (N_("Menu"), "Esc"))])

    # ----- controls ------------------------------------------------------
    def command(self, name):
        page = self.stack[-1]
        items, item = page[1], page[1][page[2]]
        if name in ("up", "down"):
            page[2] = (page[2] + (1 if name == "down" else -1)) % len(items)
        elif name in ("left", "right"):
            if item.adjust:
                item.adjust(1 if name == "right" else -1)
        elif name == "ok":
            if item.action:
                item.action()
        elif name == "back":
            self.message = ""
            if len(self.stack) > 1:
                self.stack.pop()
            elif self.app.playing:
                self.app.resume()

    def _first(self):
        """First visible line, so that the selection stays on screen."""
        items, selected = self.stack[-1][1:]
        return max(0, min(selected - VISIBLE // 2, len(items) - VISIBLE))

    def point(self, y):
        """Select the line at height y (mouse); True if there is one."""
        page = self.stack[-1]
        row = (TOP + STEP * 3 // 4 - y) // STEP
        index = self._first() + int(row)
        if 0 <= row < VISIBLE and index < len(page[1]):
            page[2] = index
            return True
        return False

    # ----- drawing -------------------------------------------------------
    def draw(self):
        title, items, selected = self.stack[-1]
        lines = draw_centered("PyVecx", 13200, 560, BRIGHT)
        if title:
            lines += draw_centered(_(title), 10000, 220, NORMAL)
        first = self._first()
        for row, item in enumerate(items[first:first + VISIBLE]):
            y = TOP - row * STEP
            chosen = first + row == selected
            z = BRIGHT if chosen else NORMAL
            value = item.value() if item.value else ""
            room = RIGHT - LEFT - (width(value) + ADVANCE * UNIT if value else 0)
            label = item.label if item.literal else _(item.label)
            label = label[:(room // UNIT + 2) // ADVANCE]
            lines += draw_text(label, LEFT, y, UNIT, z)
            if value:
                lines += draw_text(value, RIGHT - width(value), y, UNIT, z)
            if chosen:
                lines += draw_text(">", LEFT - 1900, y, UNIT, z)
        if first:
            lines.append((-600, TOP + 1900, 0, TOP + 2400, NORMAL))
            lines.append((0, TOP + 2400, 600, TOP + 1900, NORMAL))
        if first + VISIBLE < len(items):
            y = TOP - VISIBLE * STEP + 1200
            lines.append((-600, y, 0, y - 500, NORMAL))
            lines.append((0, y - 500, 600, y, NORMAL))
        if self.message:
            rows = [self.message[i:i + 31] for i in range(0, 93, 31)]
            for i, text in enumerate(rows):
                y = -16000 - 1300 * i
                lines += draw_centered(text.strip(), y, 140, BRIGHT)
        else:
            lines += draw_centered(_("Enter: select   Esc: back"), -17200, 130, DIM)
            lines += draw_centered(__version__, -19200, 100, DIM)
        return lines
