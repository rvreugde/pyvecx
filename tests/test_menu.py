# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the menu, the translations and the settings."""
import ast
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from pyvecx import i18n, menu, settings

ROOT = pathlib.Path(__file__).resolve().parent.parent


class FakeApp:
    playing, has_sound, cart, debugging = False, True, None, False

    def __init__(self):
        self.settings = dict(settings.DEFAULTS)
        self.log = []

    def games(self):
        return [("Mine Storm", None)] + [("Game %d" % i, i) for i in range(1, 15)]

    def start(self, path):
        self.log.append(("start", path))
        return "broken" if path == 2 else None

    def resume(self): self.log.append("resume")
    def restart(self): self.log.append("restart")
    def toggle_debugger(self): self.log.append("debugger")
    def quit(self): self.log.append("quit")
    def apply_settings(self):
        self.log.append("apply")
        i18n.set_language(self.settings["language"])


class MenuTest(unittest.TestCase):
    def setUp(self):
        i18n.set_language("en")
        self.addCleanup(i18n.set_language, "en")
        self.app = FakeApp()
        self.menu = menu.Menu(self.app)

    def do(self, *names):
        for name in names:
            self.menu.command(name)

    def labels(self):
        return [item.label for item in self.menu.stack[-1][1]]

    def test_main_menu_depends_on_running_game(self):
        self.assertEqual(self.labels()[0], "Choose a game")
        self.do("back")                          # nothing to go back to
        self.app.playing = True
        self.menu.open()
        self.assertEqual(self.labels()[0], "Continue")
        self.do("ok", "back", "up", "ok")
        self.assertEqual(self.app.log, ["resume", "resume", "quit"])

    def test_choose_game_and_show_error(self):
        self.do("ok", "ok", "down", "down", "ok")
        self.assertEqual(self.app.log, [("start", None), ("start", 2)])
        self.assertEqual(self.menu.message, "broken")
        self.do("back")
        self.assertEqual((self.menu.message, len(self.menu.stack)), ("", 1))

    def test_current_game_is_selected(self):
        self.app.cart = 12
        self.do("ok")
        self.assertEqual(self.menu.stack[-1][2], 12)

    def test_settings(self):
        self.do("down", "ok", "ok")
        self.assertTrue(self.app.settings["muted"])
        self.do("down", "left", "left", "ok")
        self.assertEqual(self.app.settings["volume"], 30)
        self.do(*["right"] * 12)
        self.assertEqual(self.app.settings["volume"], 100)
        self.do("down", "right", "down", "ok")
        self.assertFalse(self.app.settings["overlay"])
        self.assertFalse(self.app.settings["glow"])

    def test_choose_language(self):
        self.do("down", "ok", "up")              # the last setting
        self.assertEqual(self.menu.stack[-1][1][-1].value(), "English")
        english = self.menu.draw()
        self.do("right")
        self.assertEqual(self.app.settings["language"], "nl")
        self.assertEqual(i18n._("Quit"), "Stoppen")
        self.assertNotEqual(self.menu.draw(), english)
        self.do("ok")
        self.assertEqual(self.menu.draw(), english)

    def test_every_page_fits_on_screen(self):
        self.app.playing = True
        for language in i18n.LANGUAGES:
            i18n.set_language(language)
            self.app.settings["language"] = language
            for page in range(4):
                self.menu.open()
                if page:
                    self.do(*["down"] * page, "ok")
                for item in self.menu.stack[-1][1]:
                    self.do("down")
                    for x0, y0, x1, y1, z in self.menu.draw():
                        self.assertTrue(max(abs(x0), abs(x1)) <= 16500)
                        self.assertTrue(max(abs(y0), abs(y1)) <= 20500)
                    # label, one space and value must fit next to each other
                    if not item.literal:
                        text = i18n._(item.label)
                        if item.value and item.value():
                            text += " " + item.value()
                        self.assertLessEqual(menu.width(text),
                                             menu.RIGHT - menu.LEFT, text)

    def test_mouse_hits_the_drawn_row(self):
        self.do("ok", *["down"] * 9)             # the list has scrolled
        first = self.menu._first()
        self.assertGreater(first, 0)
        y = menu.TOP - 3 * menu.STEP + 600       # middle of the fourth line
        self.assertTrue(self.menu.point(y))
        self.assertEqual(self.menu.stack[-1][2], first + 3)
        self.assertFalse(self.menu.point(15000))

    def test_text(self):
        self.assertEqual(menu.draw_text("é", 0, 0), menu.draw_text("E", 0, 0))
        self.assertEqual(menu.draw_text("L", 10, 20, 1),
                         [(10, 26, 10, 20, 70), (10, 20, 14, 20, 70)])


class TranslationTest(unittest.TestCase):
    def test_every_text_is_translated(self):
        used = set()
        for path in [ROOT / "play.py", *(ROOT / "pyvecx").glob("*.py")]:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in ("_", "N_")
                        and isinstance(node.args[0], ast.Constant)):
                    used.add(node.args[0].value)
        self.assertGreater(len(used), 50)
        for language in set(i18n.LANGUAGES) - {"en"}:
            self.assertEqual(set(i18n.TRANSLATIONS[language]), used)

    def test_nothing_shadows_the_translation_function(self):
        for path in [ROOT / "play.py", *(ROOT / "pyvecx").glob("*.py")]:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Name) and node.id == "_":
                    self.assertIsInstance(node.ctx, ast.Load, path)
                self.assertFalse(isinstance(node, ast.arg) and node.arg == "_",
                                 path)

    def test_placeholders_match(self):
        def placeholders(text):
            return [text[i:i + 2] for i, c in enumerate(text) if c == "%"]
        for texts in i18n.TRANSLATIONS.values():
            for english, other in texts.items():
                self.assertEqual(placeholders(english), placeholders(other))

    def test_unknown_language_falls_back_to_english(self):
        i18n.set_language("xx")
        self.assertEqual(i18n._("Quit"), "Quit")


class SettingsTest(unittest.TestCase):
    def test_save_load_and_repair(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.dict(os.environ, XDG_CONFIG_HOME=folder):
            self.assertEqual(settings.load(), settings.DEFAULTS)
            changed = dict(settings.DEFAULTS, volume=80, glow=False)
            settings.save(changed)
            self.assertEqual(settings.load(), changed)
            file = pathlib.Path(folder) / "pyvecx" / "settings.json"
            file.write_text('{"volume": 900, "glow": "yes", "muted": true}')
            self.assertEqual(settings.load(),
                             dict(settings.DEFAULTS, volume=100, muted=True))
            file.write_text('{"language": "xx", "fullscreen": 1}')
            self.assertEqual(settings.load(), settings.DEFAULTS)
            file.write_text("garbage")
            self.assertEqual(settings.load(), settings.DEFAULTS)


if __name__ == "__main__":
    unittest.main()
