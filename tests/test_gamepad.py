# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the gamepads, with fake devices."""
import unittest

try:
    import pygame
    from pyvecx import gamepad
    import play
except (ImportError, SystemExit):
    pygame = None
from pyvecx.vectrex import Vectrex


class FakeStick:
    """Behaves like pygame.joystick.Joystick."""

    def __init__(self, axes, buttons=(), hat=None):
        self.axes, self.buttons, self.hat = axes, buttons, hat

    def get_numaxes(self): return len(self.axes)
    def get_axis(self, i): return self.axes[i]
    def get_numbuttons(self): return len(self.buttons)
    def get_button(self, i): return self.buttons[i]
    def get_numhats(self): return 1 if self.hat else 0
    def get_hat(self, i): return self.hat


class FakeController:
    """Behaves like pygame._sdl2.controller.Controller."""

    def __init__(self, axes, buttons):
        self.axes, self.buttons = axes, buttons

    def get_axis(self, i): return self.axes.get(i, 0)
    def get_button(self, i): return i in self.buttons


@unittest.skipIf(pygame is None, "pygame-ce is missing")
class GamepadTest(unittest.TestCase):
    def known(self, axes, buttons=(), layout="yxba"):
        pad = gamepad.KnownPad.__new__(gamepad.KnownPad)
        pad.pad = FakeController(axes, buttons)
        pad.buttons = gamepad.parse_buttons(layout)
        return pad

    def test_shape(self):
        self.assertEqual(gamepad.shape(0.1, 0.05), (0, 0))
        self.assertLess(gamepad.shape(0.13, 0)[0], 0.02)     # no jump
        self.assertAlmostEqual(gamepad.shape(0.56, 0)[0], 0.5)
        for x, y in ((1, 0), (0, -1), (0.7072, 0.7072), (1, 1)):
            self.assertAlmostEqual(max(map(abs, gamepad.shape(x, y))), 1)
        x, y = gamepad.shape(-0.7072, 0.7072)
        self.assertAlmostEqual(x, -1)
        self.assertAlmostEqual(y, 1)

    def test_known_pad(self):
        x, y, pressed = self.known(
            {pygame.CONTROLLER_AXIS_LEFTY: -32768},
            {pygame.CONTROLLER_BUTTON_A, pygame.CONTROLLER_BUTTON_Y}).read()
        self.assertEqual((x, pressed), (0, {1, 4}))
        self.assertAlmostEqual(y, 1)                         # up
        x, y, _ = self.known({}, {pygame.CONTROLLER_BUTTON_DPAD_LEFT}).read()
        self.assertEqual((x, y), (-1, 0))

    def test_plain_pad(self):
        pad = gamepad.PlainPad(FakeStick([0, 1.0], [0, 1, 0, 0, 1], (1, 0)))
        self.assertEqual(pad.read(), (1, -1.0, {2}))
        self.assertEqual(gamepad.PlainPad(FakeStick([])).read(), (0, 0, set()))

    def test_parse_buttons(self):
        self.assertEqual(len(gamepad.parse_buttons("LRab")), 4)
        for wrong in ("abx", "aabb", "abxz", ""):
            self.assertRaises(ValueError, gamepad.parse_buttons, wrong)

    def test_two_players_and_keyboard_reach_the_vectrex(self):
        rom = bytearray(0x2000)
        rom[0x1FFE:] = b"\xE0\x00"
        vec = Vectrex(rom)

        class Pads:
            def read(self, player):
                return ((0.5, -1.0, {1}), (-1.0, 0.25, {2, 4}))[player]

        play.handle_input(vec, {pygame.KSCAN_RIGHT, pygame.KSCAN_4}, Pads())
        self.assertEqual(vec.pots, [255, 1, 1, 160])
        self.assertEqual(vec.psg[14], 0xFF & ~0b10101001)
        play.handle_input(vec, set())
        self.assertEqual((vec.pots, vec.psg[14]), ([128] * 4, 0xFF))

    def test_menu_navigation(self):
        class Pads:
            state = (0, 0, {4})

            def read(self, player):
                return self.state

        pads, nav = Pads(), play.PadNavigator()
        self.assertEqual(nav.commands(pads, 0), [])      # still pressed
        pads.state = (0, -1, set())
        self.assertEqual(nav.commands(pads, 0.1), ["down"])
        self.assertEqual(nav.commands(pads, 0.3), [])
        self.assertEqual(nav.commands(pads, 0.6), ["down"])  # repeat
        pads.state = (0, 0, {4})
        self.assertEqual(nav.commands(pads, 0.7), ["ok"])
        self.assertEqual(nav.commands(pads, 0.8), [])
        pads.state = (0.9, 0.2, {3})
        self.assertEqual(nav.commands(pads, 0.9), ["back", "right"])


if __name__ == "__main__":
    unittest.main()
