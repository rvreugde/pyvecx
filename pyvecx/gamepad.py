# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gamepads: analog controls for one or two players.

Gamepads known to SDL (Xbox, PlayStation, Switch, ...) get a fixed layout.
Others work too, with their first two axes and first four buttons. The first
gamepad is player 1, the second player 2; they can be plugged in and removed
while playing.
"""
import math

import pygame
from pygame._sdl2 import controller

from pyvecx.i18n import _

DEAD_ZONE = 0.12                 # smaller deflections count as centre
DEFAULT_BUTTONS = "yxba"         # Vectrex button 1 2 3 4 (Xbox names)

FACE = {"a": pygame.CONTROLLER_BUTTON_A, "b": pygame.CONTROLLER_BUTTON_B,
        "x": pygame.CONTROLLER_BUTTON_X, "y": pygame.CONTROLLER_BUTTON_Y,
        "l": pygame.CONTROLLER_BUTTON_LEFTSHOULDER,
        "r": pygame.CONTROLLER_BUTTON_RIGHTSHOULDER}


def parse_buttons(text):
    """Check a layout such as "yxba" and return the SDL buttons."""
    text = text.lower()
    if len(text) != 4 or len(set(text)) != 4 or not set(text) <= set(FACE):
        raise ValueError(_("choose 4 different letters out of a b x y l r"))
    return [FACE[letter] for letter in text]


def shape(x, y):
    """Remove the dead zone, without a jump and equally in all directions."""
    size = math.hypot(x, y)
    if size <= DEAD_ZONE:
        return 0.0, 0.0
    amount = min(1.0, (size - DEAD_ZONE) / (1 - DEAD_ZONE))
    # A round stick only reaches 0.71 per axis diagonally; stretch that
    factor = amount / max(abs(x), abs(y))
    return x * factor, y * factor


class KnownPad:
    """Gamepad with a layout known to SDL."""

    def __init__(self, joystick, buttons):
        self.pad = controller.Controller.from_joystick(joystick)
        self.buttons = buttons

    def read(self):
        pad = self.pad
        x, y = shape(pad.get_axis(pygame.CONTROLLER_AXIS_LEFTX) / 32767,
                     -pad.get_axis(pygame.CONTROLLER_AXIS_LEFTY) / 32767)
        dx = (pad.get_button(pygame.CONTROLLER_BUTTON_DPAD_RIGHT)
              - pad.get_button(pygame.CONTROLLER_BUTTON_DPAD_LEFT))
        dy = (pad.get_button(pygame.CONTROLLER_BUTTON_DPAD_UP)
              - pad.get_button(pygame.CONTROLLER_BUTTON_DPAD_DOWN))
        pressed = {number for number, button in enumerate(self.buttons, 1)
                   if pad.get_button(button)}
        return dx or x, dy or y, pressed


class PlainPad:
    """Unknown gamepad or joystick: first axes and buttons."""

    def __init__(self, joystick):
        self.joystick = joystick

    def read(self):
        stick = self.joystick
        x = y = 0.0
        if stick.get_numaxes() >= 2:
            x, y = shape(stick.get_axis(0), -stick.get_axis(1))
        if stick.get_numhats():
            hat_x, hat_y = stick.get_hat(0)
            x, y = hat_x or x, hat_y or y
        count = min(4, stick.get_numbuttons())
        return x, y, {i + 1 for i in range(count) if stick.get_button(i)}


class Gamepads:
    def __init__(self, buttons=DEFAULT_BUTTONS):
        self.buttons = parse_buttons(buttons)
        self.players = [None, None]      # (id, gamepad) per player
        pygame.joystick.init()
        controller.init()

    def handle_event(self, event):
        """Handle an event; returns "pause", "menu" or None."""
        if event.type == pygame.JOYDEVICEADDED:
            self._connect(event.device_index)
        elif event.type == pygame.JOYDEVICEREMOVED:
            for i, player in enumerate(self.players):
                if player and player[0] == event.instance_id:
                    self.players[i] = None
                    print(_("Gamepad of player %d disconnected") % (i + 1))
        elif event.type == pygame.CONTROLLERBUTTONDOWN:
            if event.button == pygame.CONTROLLER_BUTTON_START:
                return "pause"
            if event.button == pygame.CONTROLLER_BUTTON_BACK:
                return "menu"
        return None

    def _connect(self, index):
        try:
            joystick = pygame.joystick.Joystick(index)
            number = joystick.get_instance_id()
            if None not in self.players or any(p and p[0] == number
                                               for p in self.players):
                return
            known = controller.is_controller(index)
            pad = (KnownPad(joystick, self.buttons) if known
                   else PlainPad(joystick))
        except pygame.error as err:
            print(_("Gamepad not usable: %s") % err)
            return
        i = self.players.index(None)
        self.players[i] = (number, pad)
        name = joystick.get_name()
        if not known:
            name += " " + _("(unknown layout)")
        print(_("Player %d: %s") % (i + 1, name))

    def read(self, player):
        """Return (x, y, buttons 1-4) of player 0 or 1; y is positive upwards."""
        if self.players[player] is None:
            return 0.0, 0.0, set()
        return self.players[player][1].read()
