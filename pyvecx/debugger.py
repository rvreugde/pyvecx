# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Debugger for PyVecx: stepping, breakpoints and watches.

This module only holds the logic; debugpanel.py draws the panel.
"""
import collections

from pyvecx.cpu6809 import IllegalOpcode
from pyvecx.disasm import disassemble
from pyvecx.i18n import _
from pyvecx.symbols import NAMES
from pyvecx.vectrex import SLICE

CALLS = {0x17, 0x8D, 0x9D, 0xAD, 0xBD, 0x3F}     # LBSR, BSR, JSR, SWI


def ram_base(addr):
    """Map mirrored RAM and mirrored VIA registers to a single address."""
    if 0xC800 <= addr < 0xD000:
        return 0xC800 | addr & 0x3FF
    if 0xD000 <= addr < 0xD800:
        return 0xD000 | addr & 15
    return addr


class Debugger:
    def __init__(self, vec, breakpoints=(), watches=()):
        self.vec = vec
        self.breakpoints = set(breakpoints)
        self.watches = set()
        self.running = True
        self.reason = ""
        self.history = collections.deque(maxlen=200)     # executed addresses
        self.registers = self.previous = self._registers()
        self._until = None               # kind of temporary stop
        self._skip = False               # ignore a breakpoint at the start
        self._hit = None
        self._write = vec.cpu.write
        for addr in watches:
            self.toggle_watch(addr)

    def detach(self):
        self.vec.cpu.write = self._write

    # ----- looking without side effects ----------------------------------
    def peek(self, addr):
        addr &= 0xFFFF
        if not 0xD000 <= addr < 0xD800:
            return self.vec.mem[addr]
        via = self.vec.via
        return (via.orb, via.ora, via.ddrb, via.ddra, via.t1c & 0xFF,
                via.t1c >> 8 & 0xFF, via.t1l & 0xFF, via.t1l >> 8,
                via.t2c & 0xFF, via.t2c >> 8, via.sr, via.acr, via.pcr,
                via.ifr | (0x80 if via.irq else 0), via.ier | 0x80,
                via.ora)[addr & 15]

    def instruction(self, addr):
        return disassemble(self.peek, addr, self.vec.cpu.dp, NAMES)

    def _registers(self):
        c = self.vec.cpu
        return {"PC": c.pc, "A": c.a, "B": c.b, "X": c.x, "Y": c.y, "U": c.u,
                "S": c.s, "DP": c.dp, "CC": c.cc}

    # ----- breakpoints and watches ---------------------------------------
    def toggle_breakpoint(self, addr):
        self.breakpoints ^= {addr}

    def toggle_watch(self, addr):
        """Stop as soon as this address is written to."""
        self.watches ^= {ram_base(addr)}
        if not self.watches:
            self.vec.cpu.write = self._write
            return
        write, watches = self._write, self.watches

        def watched_write(address, value):
            write(address, value)
            if ram_base(address) in watches:
                self._hit = (ram_base(address), value)
        self.vec.cpu.write = watched_write

    # ----- controls ------------------------------------------------------
    def stop(self, reason=None):
        self.running = False
        self.reason = reason or _("stopped")
        self._until = None
        self.previous, self.registers = self.registers, self._registers()

    def resume(self, until=None):
        self.running, self.reason = True, ""
        self._until, self._skip = until, True

    def step_into(self):
        if self._step():                 # after an error it has stopped already
            self.stop(_("step"))

    def step_over(self):
        """Run a subroutine in one go."""
        cpu = self.vec.cpu
        op = self.peek(cpu.pc)
        call = op in CALLS or op in (0x10, 0x11) and self.peek(cpu.pc + 1) == 0x3F
        if call:
            after = cpu.pc + self.instruction(cpu.pc)[0] & 0xFFFF
            self.resume(("over", after, cpu.s))
        else:
            self.step_into()

    def step_out(self):
        """Continue until the current subroutine returns."""
        self.resume(("out", None, self.vec.cpu.s))

    def next_frame(self):
        self.resume(("frame", None, 0))

    # ----- execution -----------------------------------------------------
    def _step(self):
        """Run 1 instruction; returns the cycles, or 0 on an error."""
        vec = self.vec
        cpu, via = vec.cpu, vec.via
        pc = cpu.pc
        self.history.append(pc)
        cpu.irq = via.irq
        try:
            cycles = cpu.step()
        except IllegalOpcode as err:
            cpu.pc = pc
            self.stop(_("error: %s") % err)
            return 0
        via.advance(cycles)
        vec.frame_done += cycles
        return cycles

    def _returned(self, before):
        """Did the instruction at `before` end a subroutine?"""
        op = self.peek(before)
        return op in (0x39, 0x3B) or op == 0x35 and self.peek(before + 1) & 0x80

    def run_frame(self):
        """Run until the frame is done or there is something to report.

        Returns (cycles, lines), like Vectrex.run_frame(). After a stop the
        lines are whatever was drawn of the frame so far.
        """
        vec = self.vec
        cpu, via = vec.cpu, vec.via
        breakpoints, until = self.breakpoints, self._until
        kind, target, stack = until or (None, None, 0)
        cycles = 0
        while self.running and cycles < SLICE:
            pc = cpu.pc
            if pc in breakpoints and not self._skip:
                self.stop(_("breakpoint"))
                break
            self._skip = False
            cycles += self._step()
            if not self.running:
                break
            if self._hit:
                self.stop(_("%s = $%02X, by $%04X")
                          % (NAMES.get(self._hit[0], "$%04X" % self._hit[0]),
                             self._hit[1], pc))
                self._hit = None
            elif kind == "over" and cpu.pc == target and cpu.s >= stack:
                self.stop(_("step"))
            elif kind == "out" and cpu.s > stack and self._returned(pc):
                self.stop(_("returned from subroutine"))
            if vec.frame_ended():
                if kind == "frame" and self.running:
                    self.stop(_("next frame"))
                return cycles, vec.beam.take_lines()
        self._hit = None
        return cycles, None if self.running else self.partial_lines()

    def partial_lines(self):
        """What has been drawn of the current frame so far."""
        self.vec.via.flush()
        beam = self.vec.beam
        lines = list(beam.lines)
        if beam.open_line is not None:
            lines.append(tuple(beam.open_line[:5]))
        return lines
