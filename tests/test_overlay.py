# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the colour overlays (needs pygame-ce)."""
import json
import os
import pathlib
import tempfile
import unittest

try:
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame
    from pyvecx import overlay
except ImportError:
    pygame = None


@unittest.skipIf(pygame is None, "pygame-ce is missing")
class OverlayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = os.environ.get("SDL_VIDEODRIVER")
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        pygame.display.init()
        pygame.display.set_mode((10, 10))

    @classmethod
    def tearDownClass(cls):
        pygame.display.quit()
        if cls.old is None:
            del os.environ["SDL_VIDEODRIVER"]
        else:
            os.environ["SDL_VIDEODRIVER"] = cls.old

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)

    def write(self, name, shapes):
        path = self.folder / name
        path.write_text(json.dumps({"shapes": shapes}))
        return path

    def test_filter_and_position(self):
        path = self.write("a.json", [
            {"type": "rect", "box": [0, 0, 100, 50], "color": "#ff0000",
             "opacity": 1, "ambient": 0.1}])
        tint, light = overlay.Overlay(path).build((200, 100), (50, 0, 100, 100))
        self.assertEqual(tint.get_at((100, 20))[:3], (255, 0, 0))
        self.assertEqual(light.get_at((100, 20))[:3], (25, 0, 0))
        for outside in ((100, 80), (10, 20), (190, 20)):
            self.assertEqual(tint.get_at(outside)[:3], (255, 255, 255))
            self.assertEqual(light.get_at(outside)[:3], (0, 0, 0))

    def test_png_transparency(self):
        picture = pygame.Surface((10, 10), pygame.SRCALPHA)
        picture.fill((0, 0, 255, 255), (0, 0, 5, 10))
        pygame.image.save(picture, str(self.folder / "b.png"))
        tint, _ = overlay.Overlay(self.folder / "b.png").build((100, 100),
                                                               (0, 0, 100, 100))
        # Dark colours let some light through
        self.assertEqual(tint.get_at((10, 50))[:3], (64, 64, 255))
        self.assertEqual(tint.get_at((90, 50))[:3], (255, 255, 255))

    def test_find_by_title(self):
        for name in ("star_ship.png", "Star Trek.json", "star_trek (old).png"):
            (self.folder / name).write_text("")
        for cart, expected in (("Star Ship (1982).vec", "star_ship.png"),
                               ("Star_Ship by Someone [a1].bin", "star_ship.png"),
                               ("Star Trek.bin", "Star Trek.json"),
                               ("StarTrek.bin", "star_trek (old).png")):
            self.assertEqual(overlay.find(self.folder / cart).name, expected)
        self.assertIsNone(overlay.find(self.folder / "Star Ship 2.vec"))

    def test_find_ignores_case_and_prefers_folder_of_cart(self):
        cart = self.folder / "FROGGER.bin"
        self.assertEqual(overlay.find(cart).name, "frogger.json")
        path = self.write("Frogger.json", [])
        self.assertEqual(overlay.find(cart), path)
        self.assertEqual(overlay.find(None).name, "minestorm.json")
        self.assertIsNone(overlay.find(self.folder / "unknown.vec"))

    def test_bad_files_give_value_error(self):
        for shape in ({"type": "star", "box": [0, 0, 1, 1], "color": "red"},
                      {"type": "rect", "color": "red"},
                      {"type": "rect", "box": [0, 0, 1, 1], "color": "blurp"}):
            with self.assertRaises(ValueError):
                overlay.Overlay(self.write("wrong.json", [shape]))
        self.assertRaises(ValueError, overlay.Overlay, self.folder / "missing.png")

    def test_included_overlays(self):
        files = list(overlay.DIRECTORY.glob("*.json"))
        self.assertTrue(files)
        for path in files:
            overlay.Overlay(path).build((66, 82), (0, 0, 66, 82))


if __name__ == "__main__":
    unittest.main()
