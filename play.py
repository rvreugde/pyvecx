#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""PyVecx: a Vectrex emulator in Python.

This file opens the window, with picture, sound and controls.

    python3 play.py                 shows the menu
    python3 play.py game.vec        starts a cartridge right away

Put cartridges (.vec, .bin or .gam) in the roms folder to see them in the menu.

Keys (by position, so the same on AZERTY and QWERTY):
    arrow keys                      joystick
    1 2 3 4  or  the four leftmost letters of the home row
             (A S D F on QWERTY, Q S D F on AZERTY)      buttons 1 to 4
    P  pause     R  reset     G  glow on/off     Esc  menu
    M  sound on/off         + and -  volume     O  colour overlay on/off
    Alt+Enter  full screen
    Left mouse button  light pen, for games such as Art Master
    F12  debugger; its keys are listed in pyvecx/debugpanel.py

Gamepad (the first one is player 1, the second one player 2):
    left stick or d-pad             joystick, analog
    Y X B A (Xbox names)            buttons 1 to 4; change them with --pad
    START                           pause
    BACK (Select, Share)            menu
In the menu, button 4 selects and button 3 goes back.

The overlay is found by name: game.vec belongs with overlays/game.png or
game.json. Without an overlay of its own a game stays white; pick one yourself
with --overlay, for example --overlay default.
"""
import argparse
import os
import pathlib
import sys
import time

from pyvecx import __version__, i18n, settings
from pyvecx.i18n import _

# Smooth scaling when the picture is enlarged to a very large screen
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "linear")
try:
    import pygame
except ImportError:
    i18n.set_language(settings.load()["language"])
    sys.exit(_("pygame-ce is missing. Install it with:  pip install pygame-ce"))

try:
    from pyvecx import audio
    from pyvecx import psg
except ImportError as err:
    audio, audio_error = None, err       # without numpy: play silently

from pyvecx import gamepad
from pyvecx import debugpanel
from pyvecx import menu
from pyvecx import overlay
from pyvecx.cpu6809 import IllegalOpcode
from pyvecx.vectrex import CLOCK, DEFAULT_ROM, FRAME_CYCLES, Vectrex

HALF_WIDTH, HALF_HEIGHT = 16500, 20500       # limits of the visible screen
FADE = 90                                    # afterglow: 0 = none, 255 = forever
GLOW_SCALE = 4
MAX_HEIGHT = 1200                            # larger screens get an enlarged picture
CARTS = pathlib.Path(__file__).resolve().parent / "roms"
CART_TYPES = (".vec", ".bin", ".gam")
MENU_TIME = 0.02                             # seconds per frame in the menu

MENU_KEYS = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left",
             pygame.K_RIGHT: "right", pygame.K_RETURN: "ok",
             pygame.K_KP_ENTER: "ok", pygame.K_SPACE: "ok",
             pygame.K_ESCAPE: "back", pygame.K_BACKSPACE: "back"}

BUTTONS = {pygame.KSCAN_1: 1, pygame.KSCAN_2: 2, pygame.KSCAN_3: 3,
           pygame.KSCAN_4: 4, pygame.KSCAN_A: 1, pygame.KSCAN_S: 2,
           pygame.KSCAN_D: 3, pygame.KSCAN_F: 4}
ARROWS = {pygame.KSCAN_LEFT: (0, -1), pygame.KSCAN_RIGHT: (0, 1),
          pygame.KSCAN_DOWN: (1, -1), pygame.KSCAN_UP: (1, 1)}

# Brightness 0..127 to a shade of grey; faint lines are lifted a little
SHADE = [int(255 * (z / 127) ** 0.6) for z in range(128)]


class Screen:
    """Draws lines with afterglow and a soft glow."""

    def __init__(self, size):
        self.glow = hasattr(pygame.transform, "gaussian_blur")
        self.overlay = None
        self.overlay_on = True
        self.resize(size)

    def set_overlay(self, item):
        self.overlay = item
        self.resize(self.size)

    def resize(self, size):
        width, height = size
        self.size = size
        self.scale = min(width / (2 * HALF_WIDTH), height / (2 * HALF_HEIGHT))
        self.center = (width / 2, height / 2)
        self.image = pygame.Surface(size)
        self.small = (max(1, width // GLOW_SCALE), max(1, height // GLOW_SCALE))
        self.line_width = max(1, round(height / 700))
        if self.overlay is not None:
            area = pygame.Rect(0, 0, round(2 * HALF_WIDTH * self.scale),
                               round(2 * HALF_HEIGHT * self.scale))
            area.center = (width // 2, height // 2)
            self.tint, self.light = self.overlay.build(size, area)

    def draw(self, lines):
        image = self.image
        image.fill((FADE, FADE, FADE), special_flags=pygame.BLEND_RGB_MULT)
        # MULT rounds up; without this the faintest grey never dies out
        image.fill((2, 2, 2), special_flags=pygame.BLEND_RGB_SUB)
        scale, (cx, cy) = self.scale, self.center
        thick = self.line_width
        # Faint lines first, so that brighter ones end up on top
        for x0, y0, x1, y1, z in sorted(lines, key=lambda line: line[4]):
            shade = SHADE[z]
            color = (shade, shade, shade)
            start = (cx + x0 * scale, cy - y0 * scale)
            if x0 == x1 and y0 == y1:
                pygame.draw.circle(image, color, start, thick)
                continue
            end = (cx + x1 * scale, cy - y1 * scale)
            pygame.draw.aaline(image, color, start, end)
            if thick > 1:
                pygame.draw.line(image, color, start, end, thick)

    def show(self, target):
        target.blit(self.image, (0, 0))
        if self.glow:
            small = pygame.transform.smoothscale(self.image, self.small)
            small = pygame.transform.gaussian_blur(small, 3)
            target.blit(pygame.transform.smoothscale(small, self.size), (0, 0),
                        special_flags=pygame.BLEND_RGB_ADD)
        if self.overlay is not None and self.overlay_on:
            target.blit(self.tint, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
            target.blit(self.light, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


def choose_overlay(choice, cart):
    """Turn --overlay (name, path, "none" or nothing) into an Overlay."""
    if choice == "none":
        return None
    if choice is None:
        path = overlay.find(cart)
        return overlay.Overlay(path) if path else None
    path = pathlib.Path(choice)
    if not path.is_file():
        path = overlay.find(pathlib.Path("overlays") / choice)
        if path is None:
            raise ValueError(_("overlay %r not found") % choice)
    return overlay.Overlay(path)


def open_audio():
    """Open the sound card; returns the output or None."""
    if audio is None:
        print(_("No sound: %s (install numpy with: pip install numpy)")
              % audio_error)
        return None
    try:
        output = audio.AudioOutput()
    except Exception as err:             # SDL error, or no sound card
        print(_("No sound: %s") % err)
        return None
    # The audio thread must not wait long for the emulator (default 5 ms)
    sys.setswitchinterval(0.0005)
    return output


def handle_input(vec, held, pads=None):
    """Turn keys and gamepads into joysticks and buttons."""
    axes = [0, 0]
    for scancode, (axis, direction) in ARROWS.items():
        if scancode in held:
            axes[axis] += direction
    keys = {BUTTONS[s] for s in held if s in BUTTONS}
    for player in range(2):
        x, y, pressed = pads.read(player) if pads else (0, 0, set())
        if player == 0:                  # the keyboard joins in
            x, y, pressed = axes[0] or x, axes[1] or y, pressed | keys
        vec.set_axis(2 * player, x)
        vec.set_axis(2 * player + 1, y)
        for number in range(1, 5):
            vec.set_button(4 * player + number, number in pressed)


class PadNavigator:
    """Turns a gamepad into menu commands, repeating while held."""

    FIRST, REPEAT = 0.4, 0.12

    def __init__(self):
        self.last = None
        self.next_time = 0
        self.buttons = {3, 4}            # must be released before it can select

    def commands(self, pads, now):
        x, y, buttons = pads.read(0)
        out = [name for number, name in ((4, "ok"), (3, "back"))
               if number in buttons - self.buttons]
        self.buttons = buttons
        direction = None
        if abs(y) > 0.5 and abs(y) >= abs(x):
            direction = "up" if y > 0 else "down"
        elif abs(x) > 0.5:
            direction = "right" if x > 0 else "left"
        if direction != self.last:
            self.last, self.next_time = direction, now + self.FIRST
            if direction:
                out.append(direction)
        elif direction and now >= self.next_time:
            self.next_time = now + self.REPEAT
            out.append(direction)
        return out


class App:
    """Ties together emulator, window, sound, controls and menu."""

    def __init__(self, args):
        self.pointer_until = 0           # show the pointer until this time
        self.args = args
        self.rom = args.rom.read_bytes()
        self.settings = settings.load()
        self.saved = dict(self.settings)
        self.vec = self.chip = self.cart = self.panel = None
        self.running, self.paused, self.menu_open = True, False, True
        self.fullscreen = False
        self.held = set()
        self.wait_release = False        # ignore buttons still held from the menu

        pygame.display.init()
        size = (args.height * HALF_WIDTH // HALF_HEIGHT, args.height)
        self.window = pygame.display.set_mode(size, pygame.RESIZABLE)
        self.windowed = size             # size to return to from full screen
        pygame.display.set_caption("PyVecx")
        self.screen = Screen(self.window.get_size())
        self.layout()
        self.sound = None if args.mute else open_audio()
        self.pads = gamepad.Gamepads(args.pad)
        self.navigator = PadNavigator()
        self.apply_settings()
        self.menu = menu.Menu(self)
        self.reset_clock()
        if args.cart:
            error = self.start(args.cart, args.overlay)
            if error:
                raise ValueError(error)
        else:
            self._load_overlay(args.overlay)
            self.open_menu()

    # ----- actions for the menu ------------------------------------------
    @property
    def playing(self):
        return self.vec is not None

    @property
    def has_sound(self):
        return self.sound is not None

    def games(self):
        """Mine Storm and every cartridge in the roms folder."""
        found = []
        if CARTS.is_dir():
            found = sorted((p for p in CARTS.iterdir()
                            if p.suffix.lower() in CART_TYPES and p.is_file()),
                           key=lambda p: p.name.lower())
        return [("Mine Storm", None)] + [(p.stem.replace("_", " "), p)
                                         for p in found]

    def start(self, cart, overlay_choice=None):
        """Start a game (None = Mine Storm); returns the error if it fails."""
        try:
            vec = Vectrex(self.rom, cart.read_bytes() if cart else b"")
        except (OSError, ValueError) as err:
            return str(err)
        self.vec, self.cart = vec, cart
        if self.panel:
            self.panel.attach(vec)
        if self.sound:
            vec.sound_log = []
            self.chip = psg.PSG()
        self._load_overlay(overlay_choice)
        self.resume()
        return None

    def _load_overlay(self, choice):
        try:
            item = choose_overlay(choice, self.cart)
        except ValueError as err:        # a game can be played without one
            print(_("No overlay: %s") % err)
            item = None
        self.screen.set_overlay(item)

    def restart(self):
        self.vec.reset()
        self.resume()

    @property
    def debugging(self):
        return self.panel is not None

    def toggle_debugger(self):
        """Open or close the debug panel, and adjust the window width."""
        width, height = self.windowed
        if self.panel:
            width -= self.panel.width
            self.panel.close()
            self.panel = None
        else:
            self.panel = debugpanel.DebugPanel(self.vec)
            width += self.panel.width
        self.windowed = (max(200, width), height)
        if not self.fullscreen:
            pygame.display.set_mode(self.windowed, pygame.RESIZABLE)
        self.layout()
        self.resume()

    def set_fullscreen(self, on):
        """Switch between full screen and a window; returns False if it fails."""
        size, flags = self.windowed, pygame.RESIZABLE
        if on:
            size, flags = pygame.display.get_desktop_sizes()[0], pygame.FULLSCREEN
            if size[1] > MAX_HEIGHT:     # drawing every pixel would take too long
                size = (round(size[0] * 1080 / size[1]), 1080)
                flags |= pygame.SCALED
        try:
            pygame.display.set_mode(size, flags)
        except pygame.error as err:
            print(_("No full screen: %s") % err)
            return False
        self.fullscreen = on
        self.layout()
        self.reset_clock()
        return True

    def show_cursor(self):
        """Hide a mouse pointer at rest while playing full screen."""
        pygame.mouse.set_visible(not self.fullscreen or self.menu_open
                                 or self.panel is not None
                                 or self.pointer_until > 0)

    def layout(self):
        """Divide the window between the game and the debug panel."""
        self.window = pygame.display.get_surface()
        width, height = self.window.get_size()
        side = min(self.panel.width, width - 100) if self.panel else 0
        self.window.fill((0, 0, 0))
        # The game gets the largest area with the proportions of the Vectrex
        scale = min((width - side) / HALF_WIDTH, height / HALF_HEIGHT)
        area = pygame.Rect(0, 0, round(HALF_WIDTH * scale),
                           round(HALF_HEIGHT * scale))
        area.center = ((width - side) // 2, height // 2)
        self.area = area.clip((0, 0, width - side, height))
        self.view = self.window.subsurface(self.area)
        self.side = (self.window.subsurface((width - side, 0, side, height))
                     if side > 0 else None)
        self.screen.resize(self.view.get_size())
        self.show_cursor()

    def quit(self):
        self.running = False

    def resume(self):
        self.menu_open = self.paused = False
        self.held.clear()
        self.wait_release = True
        pygame.key.set_repeat()          # no key repeat
        self.show_cursor()
        self.reset_clock()

    def open_menu(self):
        self.menu_open = True
        self.vec and self.vec.set_pen(None)
        self.menu.open()
        self.navigator = PadNavigator()
        pygame.key.set_repeat(400, 80)
        self.show_cursor()
        if self.sound:
            self.sound.pause()
        pygame.display.set_caption("PyVecx")

    def apply_settings(self):
        values = self.settings
        i18n.set_language(values["language"])
        if values["fullscreen"] != self.fullscreen:
            if not self.set_fullscreen(values["fullscreen"]):
                values["fullscreen"] = self.fullscreen
        self.screen.overlay_on = values["overlay"]
        self.screen.glow = values["glow"] and hasattr(pygame.transform,
                                                      "gaussian_blur")
        if self.sound:
            self.sound.volume = values["volume"] / 100
            self.sound.muted = values["muted"]

    def close(self):
        if self.settings != self.saved:
            settings.save(self.settings)
        if self.sound:
            self.sound.close()

    # ----- events --------------------------------------------------------
    def reset_clock(self):
        self.next_time = self.stats_time = time.perf_counter()
        self.busy = self.emulated = 0

    def toggle_pause(self):
        self.paused = not self.paused
        if self.sound:
            self.sound.pause()

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.quit()
            return
        request = self.pads.handle_event(event)
        if request == "menu":
            if self.menu_open:
                self.menu.command("back")
            else:
                self.open_menu()
        elif request == "pause" and not self.menu_open:
            self.toggle_pause()
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RETURN and event.mod & pygame.KMOD_ALT:
                self.settings["fullscreen"] = not self.settings["fullscreen"]
                self.apply_settings()
            elif self.menu_open:
                if event.key in MENU_KEYS:
                    self.menu.command(MENU_KEYS[event.key])
            elif self.panel and self.panel.handle_key(event):
                self.after_debug_key()
            else:
                self.held.add(event.scancode)
                self.game_key(event.key)
        elif event.type == pygame.KEYUP:
            self.held.discard(event.scancode)
        elif event.type == pygame.WINDOWFOCUSLOST:
            self.held.clear()
            if self.vec:
                self.vec.set_pen(None)
        elif event.type == pygame.VIDEORESIZE:
            if not self.fullscreen:
                self.windowed = pygame.display.get_surface().get_size()
            self.layout()
        elif (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
              and self.side and event.pos[0] >= self.side.get_abs_offset()[0]):
            self.panel.click(event.pos[1])
            self.draw_panel()
        elif not self.menu_open and event.type in (
                pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            self.move_pen(event)
        elif self.menu_open and event.type == pygame.MOUSEMOTION:
            self.menu.point(self.beam_y(event.pos))
        elif self.menu_open and event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1 and self.menu.point(self.beam_y(event.pos)):
                self.menu.command("ok")
            elif event.button == 3:
                self.menu.command("back")
        elif self.menu_open and event.type == pygame.MOUSEWHEEL and event.y:
            self.menu.command("up" if event.y > 0 else "down")

    def after_debug_key(self):
        """Show the result of a debugger command."""
        if self.panel.debugger.running:
            self.paused = False
            self.reset_clock()
        else:
            self.held.clear()
            if self.sound:
                self.sound.pause()
            self.show_stopped()

    def show_stopped(self):
        """Draw the unfinished frame on which the game was stopped."""
        self.screen.image.fill((0, 0, 0))
        self.screen.draw(self.panel.debugger.partial_lines())
        self.screen.show(self.view)
        self.draw_panel()
        pygame.display.flip()

    def draw_panel(self):
        if self.side:
            self.panel.draw(self.side)

    def crash(self, error):
        """The game executes garbage: stop and show where in the debugger."""
        if not self.panel:
            self.toggle_debugger()
        self.panel.debugger.stop(_("error: %s") % error)
        self.panel.follow()
        self.after_debug_key()

    def move_pen(self, event):
        """The mouse is a light pen while its left button is down."""
        if event.type == pygame.MOUSEMOTION:
            down = event.buttons[0]
        elif event.button == 1:
            down = event.type == pygame.MOUSEBUTTONDOWN
        else:
            return
        x = (event.pos[0] - self.area.centerx) / self.screen.scale
        self.vec.set_pen((x, self.beam_y(event.pos)) if down else None)
        self.pointer_until = time.perf_counter() + 2
        self.show_cursor()

    def beam_y(self, position):
        return (self.area.centery - position[1]) / self.screen.scale

    def game_key(self, key):
        values = self.settings
        if key == pygame.K_ESCAPE:
            self.open_menu()
        elif key == pygame.K_p:
            self.toggle_pause()
        elif key == pygame.K_F12:
            self.toggle_debugger()
        elif key == pygame.K_r:
            self.vec.reset()
        elif key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):
            values["volume"] = min(100, values["volume"] + 10)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            values["volume"] = max(0, values["volume"] - 10)
        elif key == pygame.K_m:
            values["muted"] = not values["muted"]
        elif key == pygame.K_o:
            values["overlay"] = not values["overlay"]
        elif key == pygame.K_g:
            values["glow"] = not values["glow"]
        self.apply_settings()

    # ----- loop ----------------------------------------------------------
    def run(self):
        while self.running:
            for event in pygame.event.get():
                self.handle_event(event)
            if not self.running:
                break
            if self.menu_open:
                self.menu_frame()
            elif self.paused:
                time.sleep(0.02)
                self.reset_clock()
            elif self.panel and not self.panel.debugger.running:
                self.show_stopped()
                time.sleep(0.03)
                self.reset_clock()
            else:
                self.game_frame()

    def menu_frame(self):
        start = time.perf_counter()
        for name in self.navigator.commands(self.pads, start):
            if self.menu_open:
                self.menu.command(name)
        if not self.menu_open or not self.running:
            return
        self.draw_panel()
        self.screen.draw(self.menu.draw())
        self.screen.show(self.view)
        pygame.display.flip()
        time.sleep(max(0, MENU_TIME - (time.perf_counter() - start)))

    def game_frame(self):
        start = time.perf_counter()
        if 0 < self.pointer_until < start:
            self.pointer_until = 0
            self.show_cursor()
        pads = self.pads
        if self.wait_release:
            if any(pads.read(player)[2] for player in range(2)):
                pads = None
            else:
                self.wait_release = False
        handle_input(self.vec, self.held, pads)
        try:
            if self.panel:
                cycles, lines = self.panel.debugger.run_frame()
            else:
                cycles, lines = self.vec.run_frame()
        except IllegalOpcode as err:
            self.crash(err)
            return
        if self.panel and not self.panel.debugger.running:
            self.panel.follow()
            self.after_debug_key()
            return
        duration = cycles / CLOCK
        if self.sound:
            stock = self.sound.add(self.chip.render(*self.vec.take_sound()))
            # The sound card has its own clock: adjust the pace slightly
            error = stock - duration / 2 - audio.TARGET
            duration *= 1 + max(-0.05, min(0.05, error))
        if lines is not None:            # otherwise the frame is not done yet
            self.screen.draw(lines)
            self.screen.show(self.view)
        if self.panel and start >= self.panel.next_draw:
            self.panel.next_draw = start + 0.2   # 5 times per second is enough
            self.draw_panel()
        self.busy += time.perf_counter() - start
        pygame.display.flip()
        self.emulated += cycles

        # Wait until this frame would be over on a real Vectrex as well
        self.next_time += duration
        now = time.perf_counter()
        if self.next_time > now:
            time.sleep(self.next_time - now)
        elif now - self.next_time > 0.1:         # too slow: do not catch up
            self.next_time = now

        now = time.perf_counter()
        if now - self.stats_time >= 1:
            speed = self.emulated / CLOCK / (now - self.stats_time)
            pygame.display.set_caption(
                _("PyVecx - %.0f%% speed, %.1f ms per frame")
                % (speed * 100, self.busy * 1000 * FRAME_CYCLES / self.emulated))
            self.stats_time = now
            self.busy = self.emulated = 0


def main():
    i18n.set_language(settings.load()["language"])
    parser = argparse.ArgumentParser(description=_("PyVecx, a Vectrex emulator"))
    parser.add_argument("--version", action="version",
                        version="PyVecx %s, GPL-3.0-or-later" % __version__)
    parser.add_argument("cart", nargs="?", type=pathlib.Path,
                        help=_("cartridge (.vec, .bin or .gam); "
                               "without one: the menu"))
    parser.add_argument("--rom", type=pathlib.Path, default=DEFAULT_ROM,
                        help=_("system ROM (default: rom.dat)"))
    parser.add_argument("--height", type=int, default=820,
                        help=_("height of the window (default 820)"))
    parser.add_argument("--overlay", metavar="NAME",
                        help=_("name or file of an overlay, or none"))
    parser.add_argument("--pad", metavar="BUTTONS",
                        default=gamepad.DEFAULT_BUTTONS,
                        help=_("gamepad buttons for buttons 1-4, out of "
                               "a b x y l r (default %(default)s)"))
    parser.add_argument("--mute", action="store_true", help=_("without sound"))
    args = parser.parse_args()
    try:
        gamepad.parse_buttons(args.pad)
    except ValueError as err:
        parser.error("--pad: %s" % err)
    try:
        app = App(args)
    except (OSError, ValueError) as err:
        sys.exit(_("Error: %s") % err)
    try:
        app.run()
    finally:
        app.close()


if __name__ == "__main__":
    try:
        main()
    finally:
        pygame.quit()
