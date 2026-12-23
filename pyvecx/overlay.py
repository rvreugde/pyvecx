# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour overlays: tinted sheets in front of the black-and-white screen.

An overlay is a PNG image or a JSON file. With a PNG the colour acts as the
sheet, and transparent parts leave the picture alone. A JSON file describes
shapes, which are stacked in order:

    {"name": "Example",
     "shapes": [
        {"type": "rect", "box": [0, 0, 100, 20], "color": "#ffcc33"},
        {"type": "ellipse", "box": [20, 30, 60, 48], "color": "#33ccff"},
        {"type": "polygon", "points": [[0, 90], [50, 80], [100, 90]],
         "color": "#ff5544"}]}

Sizes are percentages of the screen: x from left to right, y from top to
bottom; a box is [x, y, width, height]. Each shape can also have:
    opacity  0..1  how strongly the sheet tints (default 0.85)
    ambient  0..1  how visible the sheet itself is (default 0.07)
    line     draw only an outline, with this thickness in percent
    radius   rounded corners of a rect, in percent
"""
import json
import pathlib
import re

import pygame

from pyvecx.i18n import _

DIRECTORY = pathlib.Path(__file__).resolve().parent.parent / "overlays"
OPACITY = 0.85
AMBIENT = 0.07
PICTURE_OPACITY = 0.75           # the same for a PNG, which is often much darker
PICTURE_AMBIENT = 0.12
SMOOTH = 2                       # draw larger and scale down: smooth edges


def title(name):
    """The bare title: "Star Ship (1982)" and "star_ship" are the same."""
    short = re.sub(r"[(\[].*| by .*", "", name.lower())
    return re.sub(r"[\W_]", "", short) or name.lower()


def find(cart):
    """Find the overlay of a cartridge (None = Mine Storm).

    Looks next to the cartridge first, then in overlays. An overlay with
    exactly the same name (ignoring case) goes before one with the same title.
    """
    name = cart.stem if cart else "minestorm"
    for folder in ([cart.parent] if cart else []) + [DIRECTORY]:
        if not folder.is_dir():
            continue
        paths = sorted(folder.iterdir())
        for simplify in (str.lower, title):
            for suffix in (".png", ".json"):
                for path in paths:
                    if (path.suffix.lower() == suffix
                            and simplify(path.stem) == simplify(name)):
                        return path
    return None


class Overlay:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.picture = None
        self.shapes = []
        try:
            if self.path.suffix.lower() == ".json":
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.shapes = data["shapes"]
                self._render(self._blank((40, 50)), self._blank((40, 50)))
            else:
                self.picture = pygame.image.load(str(self.path))
        except (OSError, ValueError, KeyError, TypeError, IndexError,
                AttributeError, pygame.error) as err:
            raise ValueError(_("overlay %s is not usable: %s: %s")
                             % (self.path.name, type(err).__name__, err))

    @staticmethod
    def _blank(size, color=(0, 0, 0)):
        surface = pygame.Surface(size, 0, 32)
        surface.fill(color)
        return surface

    def build(self, size, rect):
        """Return (filter, light) for a window of `size`.

        The picture is multiplied by the filter; then the light is added: the
        faint light from the room that the sheet itself reflects. `rect` is
        the part of the window that holds the screen of the Vectrex.
        """
        rect = pygame.Rect(rect)
        if self.picture is not None:
            picture = pygame.transform.smoothscale(
                self.picture.convert_alpha(), rect.size)
            tint = self._blank(rect.size, (255, 255, 255))
            tint.blit(picture, (0, 0))
            # Even a dark sheet lets some light of every colour through
            level = int(255 * PICTURE_OPACITY)
            tint.fill((level,) * 3, special_flags=pygame.BLEND_RGB_MULT)
            tint.fill((255 - level,) * 3, special_flags=pygame.BLEND_RGB_ADD)
            light = self._blank(rect.size)
            light.blit(picture, (0, 0))
            level = int(255 * PICTURE_AMBIENT)
            light.fill((level, level, level), special_flags=pygame.BLEND_RGB_MULT)
        else:
            big = (rect.width * SMOOTH, rect.height * SMOOTH)
            tint = self._blank(big, (255, 255, 255))
            light = self._blank(big)
            self._render(tint, light)
            tint = pygame.transform.smoothscale(tint, rect.size)
            light = pygame.transform.smoothscale(light, rect.size)
        full_tint = self._blank(size, (255, 255, 255)).convert()
        full_light = self._blank(size).convert()
        full_tint.blit(tint, rect)
        full_light.blit(light, rect)
        return full_tint, full_light

    def _render(self, tint, light):
        width, height = tint.get_size()
        for shape in self.shapes:
            color = pygame.Color(shape["color"])
            opacity = max(0.0, min(1.0, float(shape.get("opacity", OPACITY))))
            ambient = max(0.0, min(1.0, float(shape.get("ambient", AMBIENT))))
            filtered = [int(255 - opacity * (255 - c)) for c in color[:3]]
            glowing = [int(ambient * c) for c in color[:3]]
            line = shape.get("line", 0)
            line = max(1, round(line * width / 100)) if line else 0
            for surface, value in ((tint, filtered), (light, glowing)):
                self._shape(surface, shape, value, line, width, height)

    @staticmethod
    def _shape(surface, shape, color, line, width, height):
        kind = shape["type"]
        if kind == "polygon":
            points = [(x * width / 100, y * height / 100)
                      for x, y in shape["points"]]
            pygame.draw.polygon(surface, color, points, line)
            return
        x, y, w, h = shape["box"]
        left, top = round(x * width / 100), round(y * height / 100)
        right = round((x + w) * width / 100)
        bottom = round((y + h) * height / 100)
        rect = pygame.Rect(left, top, right - left, bottom - top)
        if kind == "rect":
            radius = round(shape.get("radius", 0) * width / 100)
            pygame.draw.rect(surface, color, rect, line, border_radius=radius)
        elif kind == "ellipse":
            pygame.draw.ellipse(surface, color, rect, line)
        else:
            raise ValueError(_("unknown type of shape: %r") % kind)
