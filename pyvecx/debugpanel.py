# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""The debug panel next to the game.

Keys:
    F5   continue / stop           F10  step, a subroutine in one go
    F11  step (or F7)              Shift+F11  to the end of the subroutine
    F8   next frame                F9   breakpoint on the selected line
Only while the game is stopped:
    arrows  select a line          PgUp/PgDn  scroll through memory
    Home  back to PC               G  go to code at an address
    M  go to memory at an address  B  breakpoint at an address
    W  stop when an address is written to
An address is hexadecimal (C825) or a name (Vec_Loop_Count, Wait_Recal).
"""
import pygame

from pyvecx import symbols
from pyvecx.debugger import Debugger
from pyvecx.disasm import previous
from pyvecx.i18n import N_, _

COLUMNS = 50
MARGIN = 8
FONTS = "dejavusansmono,liberationmono,ubuntumono,notosansmono,couriernew"

BACK, PLAIN, FAINT = (16, 18, 24), (205, 210, 220), (115, 122, 138)
TITLE, CHANGED, STOP = (110, 180, 255), (255, 200, 80), (255, 105, 95)
CURSOR, CURRENT = (38, 44, 60), (34, 74, 52)

HELP = (N_("F5 continue/stop  F10 over  F11 into  F8 frame"),
        N_("F9 breakpoint   shift+F11 out   F12 close"),
        N_("G code  M memory  B breakpoint  W watch"))
PROMPTS = {pygame.K_g: N_("Code at address"), pygame.K_m: N_("Memory at address"),
           pygame.K_b: N_("Breakpoint at address"), pygame.K_w: N_("Watch at address")}


class DebugPanel:
    def __init__(self, vec):
        pygame.font.init()
        path = pygame.font.match_font(FONTS)
        self.font = pygame.font.Font(path, 14)
        self.char, self.line = self.font.size("0")[0], self.font.get_linesize()
        self.width = COLUMNS * self.char + 2 * MARGIN
        self.debugger = Debugger(vec)
        self.cursor = self.top = vec.cpu.pc
        self.memory = 0xC800
        self.prompt = None               # (key, text typed so far)
        self.error = ""
        self.rows = []                   # (y, address) of the code lines
        self.next_draw = 0

    def attach(self, vec):
        """Continue with a new game; breakpoints are kept."""
        old = self.debugger
        old.detach()
        self.debugger = Debugger(vec, old.breakpoints, old.watches)

    def close(self):
        self.debugger.detach()

    def follow(self):
        """Show the code around PC."""
        self.cursor = self.debugger.vec.cpu.pc
        rows = [address for row, address in self.rows]
        if self.cursor not in rows[:-4]:
            self.top = self.cursor
            for step in range(3):
                self.top = previous(self.debugger.peek, self.top)

    # ----- controls ------------------------------------------------------
    def handle_key(self, event):
        """Handle a key; True if the panel used it."""
        debugger, key = self.debugger, event.key
        if self.prompt:
            self._type(event)
            return True
        if key == pygame.K_F5:
            if debugger.running:
                debugger.stop()
                self.follow()
            else:
                debugger.resume()
            return True
        if key == pygame.K_F9:
            debugger.toggle_breakpoint(self.cursor)
            return True
        if key in (pygame.K_F7, pygame.K_F8, pygame.K_F10, pygame.K_F11):
            if debugger.running:
                debugger.stop()
            elif key == pygame.K_F8:
                debugger.next_frame()
            elif key == pygame.K_F10:
                debugger.step_over()
            elif event.mod & pygame.KMOD_SHIFT:
                debugger.step_out()
            else:
                debugger.step_into()
            self.follow()
            return True
        if debugger.running:
            return False                 # the rest is for the game

        if key in PROMPTS:
            self.prompt, self.error = (key, ""), ""
        elif key == pygame.K_HOME:
            self.follow()
        elif key == pygame.K_PAGEUP:
            self.memory = (self.memory - 64) & 0xFFFF
        elif key == pygame.K_PAGEDOWN:
            self.memory = (self.memory + 64) & 0xFFFF
        elif key == pygame.K_DOWN:
            length = debugger.instruction(self.cursor)[0]
            self.cursor = (self.cursor + length) & 0xFFFF
            if self.cursor not in [a for row, a in self.rows[:-1]]:
                self.top = (self.top + debugger.instruction(self.top)[0]) & 0xFFFF
        elif key == pygame.K_UP:
            self.cursor = previous(debugger.peek, self.cursor)
            if self.cursor not in [a for row, a in self.rows]:
                self.top = self.cursor
        else:
            return False
        return True

    def _type(self, event):
        kind, text = self.prompt
        if event.key == pygame.K_ESCAPE:
            self.prompt, self.error = None, ""
        elif event.key == pygame.K_BACKSPACE:
            self.prompt = (kind, text[:-1])
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            try:
                address = symbols.parse(text)
            except ValueError:
                self.error = _("unknown address")
                return
            self.prompt, self.error = None, ""
            if kind == pygame.K_g:
                self.cursor = self.top = address
            elif kind == pygame.K_m:
                self.memory = address & 0xFFF8
            elif kind == pygame.K_b:
                self.debugger.toggle_breakpoint(address)
            else:
                self.debugger.toggle_watch(address)
        elif event.unicode and event.unicode.isprintable() and len(text) < 24:
            self.prompt = (kind, text + event.unicode)

    def click(self, y):
        """Click on a code line: breakpoint on or off."""
        for top, address in self.rows:
            if top <= y < top + self.line:
                self.debugger.toggle_breakpoint(address)

    # ----- drawing -------------------------------------------------------
    def draw(self, target):
        target.fill(BACK)
        d = self.debugger
        cpu, via, beam = d.vec.cpu, d.vec.via, d.vec.beam
        height = target.get_height()
        y = MARGIN

        def text(value, column=0, color=PLAIN, row=0):
            image = self.font.render(value, True, color)
            target.blit(image, (MARGIN + column * self.char, y + row * self.line))

        # State and registers
        if d.running:
            text(_("RUNNING"), color=TITLE)
        else:
            text((_("STOPPED: ") + d.reason)[:COLUMNS], color=STOP)
        y += self.line * 3 // 2
        now, before = d._registers(), d.previous
        places = (("PC", 0, 0, 4), ("X", 9, 0, 4), ("Y", 17, 0, 4),
                  ("U", 25, 0, 4), ("S", 33, 0, 4), ("A", 0, 1, 2),
                  ("B", 9, 1, 2), ("DP", 17, 1, 2))
        for name, column, row, digits in places:
            text(name, column, FAINT, row)
            changed = not d.running and now[name] != before[name]
            text("%0*X" % (digits, now[name]), column + len(name) + 1,
                 CHANGED if changed else PLAIN, row)
        text("CC", 25, FAINT, 1)
        for i, flag in enumerate("EFHINZVC"):
            on = cpu.cc >> (7 - i) & 1
            changed = not d.running and (cpu.cc ^ before["CC"]) >> (7 - i) & 1
            text(flag if on else "-", 28 + i,
                 CHANGED if changed else PLAIN if on else FAINT, 1)
        y += self.line * 5 // 2

        # Reserve the fixed blocks at the bottom first; code gets the rest
        fixed = 8 + 1 + 1 + 1 + 4 + 1 + 2 + 1 + len(HELP)
        room = (height - MARGIN - y) // self.line - fixed
        text(_("CODE"), color=TITLE)
        y += self.line
        self.rows = []
        if d.running:
            text(_("(F5 to stop)"), color=FAINT)
            y += max(1, room) * self.line
        else:
            address = self.top
            for step in range(max(1, room)):
                self._code_row(target, y, address, cpu.pc)
                self.rows.append((y, address))
                address = (address + d.instruction(address)[0]) & 0xFFFF
                y += self.line

        # Memory
        text(_("MEMORY"), color=TITLE)
        text(symbols.NAMES.get(self.memory, ""), 10, FAINT)
        y += self.line
        for row in range(8):
            base = (self.memory + 8 * row) & 0xFFFF
            data = [d.peek(base + i) for i in range(8)]
            text("%04X" % base, 0, FAINT)
            text(" ".join("%02X" % b for b in data), 6)
            text("".join(chr(b) if 32 <= b < 127 else "." for b in data), 31,
                 FAINT)
            y += self.line
        text("STACK", color=TITLE)
        text(" ".join("%02X" % d.peek(cpu.s + i) for i in range(13)), 6)
        y += self.line * 3 // 2

        # VIA and beam
        text("VIA", color=TITLE)
        text("T1 %04X/%04X  T2 %04X  SR %02X  ACR %02X  PCR %02X" % (
            via.t1c & 0xFFFF, via.t1l, via.t2c, via.sr, via.acr, via.pcr), 6)
        y += self.line
        text("ORA %02X  ORB %02X  IFR %02X  IER %02X" % (
            via.ora, via.orb, d.peek(0xD00D), via.ier), 6)
        y += self.line
        text(_("BEAM"), color=TITLE)
        text("x %d  y %d  z %d%s" % (beam.x, beam.y, beam.z,
                                     "  " + _("on") if via.cb2 else ""), 8)
        y += self.line
        points = ["%04X" % a for a in sorted(d.breakpoints)]
        points += ["W:%04X" % a for a in sorted(d.watches)]
        text("STOPS", color=TITLE)
        text(" ".join(points)[:COLUMNS - 8] or _("none"), 8,
             STOP if points else FAINT)
        y += self.line * 3 // 2

        if self.prompt:
            text("%s: %s_" % (_(PROMPTS[self.prompt[0]]), self.prompt[1]),
                 color=CHANGED)
            text(self.error, 0, STOP, 1)
        else:
            for row, line in enumerate(HELP):
                text(_(line), 0, FAINT, row)

    def _code_row(self, target, y, address, pc):
        d = self.debugger
        length, code = d.instruction(address)
        if address in (pc, self.cursor):
            color = CURRENT if address == pc else CURSOR
            target.fill(color, (0, y, target.get_width(), self.line))
        label = symbols.NAMES.get(address, "")
        data = " ".join("%02X" % d.peek(address + i) for i in range(min(length, 3)))
        parts = [("\u25cf" if address in d.breakpoints else " ", 0, STOP),
                 (">" if address == pc else " ", 1, CHANGED),
                 ("%04X" % address, 2, TITLE if label else FAINT),
                 (data, 7, FAINT), (code[:COLUMNS - 17], 16, PLAIN)]
        end = 17 + len(code)
        if label and end + len(label) + 1 < COLUMNS:
            parts.append((label, COLUMNS - len(label), TITLE))
        for value, column, color in parts:
            if value.strip():
                image = self.font.render(value, True, color)
                target.blit(image, (MARGIN + column * self.char, y))
