#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Vectrex itself: CPU, memory, VIA, beam, joystick and sound registers.

Memory map:
    $0000-$7FFF  cartridge (32 KB, or 2 banks of 32 KB through PB6)
    $2000-$27FF  extra RAM of the Animaction cartridge
    $C800-$CFFF  RAM, 1 KB, mirrored
    $D000-$D7FF  VIA, 16 registers, mirrored
    $D800-$DFFF  RAM and VIA at once (only useful for writing)
    $E000-$FFFF  system ROM with Mine Storm

Use play.py to play. From the command line this file starts the system ROM
without a window and shows the state after a number of frames:
    python3 -m pyvecx.vectrex [--rom rom.dat] [--cart game.vec] [--frames 200]
"""
import argparse
import pathlib
import sys

from pyvecx.beam import Beam
from pyvecx.cpu6809 import CPU6809
from pyvecx.i18n import _
from pyvecx.via6522 import VIA6522

CLOCK = 1500000
FRAME_CYCLES = 30000             # 50 frames per second
SLICE = 36000                    # run_frame() returns at least this often
MAX_FRAME = 4 * FRAME_CYCLES     # longer than this is not a frame any more
DEFAULT_ROM = pathlib.Path(__file__).resolve().parent.parent / "rom.dat"

# What addresses without memory read as. Mine Storm has a bug: a fireball mine
# that is hit while it still grows gets a shape from an address without memory.
# With $01, the end of a list of lines, that shape is empty. With $FF the game
# hangs for seconds, while it draws thousands of lines.
UNUSED = 0x01

# Variables of the system ROM
VEC_LOOP_COUNT = 0xC825          # 16-bit, +1 per frame (Wait_Recal)


class Vectrex:
    def __init__(self, rom, cart=b""):
        if len(rom) != 0x2000:
            raise ValueError(_("the system ROM must be 8192 bytes, not %d")
                             % len(rom))
        if len(cart) > 0x10000:
            raise ValueError(_("cartridges above 64 KB are not supported"))
        # A flat map of 64 KB; unused addresses read as UNUSED
        self.mem = bytearray([UNUSED]) * 0x10000
        self.mem[0:min(len(cart), 0x8000)] = cart[:0x8000]
        # Above 32 KB, PB6 of the VIA selects the bank
        self.banks = None
        if len(cart) > 0x8000:
            cart = cart.ljust(0x10000, b"\xFF")
            self.banks = (cart[:0x8000], cart[0x8000:])
        self.bank = 0
        # Only Animaction has RAM, but it does no harm to other small games
        self.cart_ram = len(cart) <= 0x2000
        self.mem[0xC800:0xD000] = bytes(0x800)
        self.mem[0xD800:0xE000] = bytes(0x800)
        self.mem[0xE000:] = rom

        # Joystick axes (player 1 X/Y, player 2 X/Y): 0..255, 128 = centre
        self.pots = [128, 128, 128, 128]
        self.psg = [0] * 16              # registers of the AY-3-8912
        self.psg_select = 0
        self.sound_log = None            # list of (clock, register, value)
        self.sound_dac = 0

        self.via = VIA6522(self._read_port_a, self._read_port_b,
                           self._write_port_a, self._write_port_b)
        self.beam = Beam(self.via)
        self.beam.on_pen = self._pen_sees_beam
        self.via.on_segment = self.beam.advance
        self.cpu = CPU6809(*self._make_bus())
        self.reset()

    def reset(self):
        """Like the reset button: RAM is preserved."""
        self.psg[:] = [0] * 16
        self.psg[14] = 0xFF              # buttons: 0 = pressed
        self.psg_select = 0
        if self.sound_log is not None:
            for reg in range(14):
                self._log_sound(reg, 0)
        self.via.reset()
        self.beam.reset()
        self._select_bank()
        self.cpu.reset()
        self.frame_done = 0              # cycles of the current frame
        self.frame_loads = 0             # via.t2_loads when last looked at
        self.synced = False              # does the game use timer 2 per frame?

    # ----- memory --------------------------------------------------------
    def _make_bus(self):
        """Read and write functions as closures: saves lookups."""
        mem = self.mem
        via_read, via_write = self.via.read, self.via.write
        cart_ram = self.cart_ram

        def read(addr):
            if 0xD000 <= addr < 0xD800:
                return via_read(addr & 15)
            return mem[addr]

        def write(addr, value):
            if 0xC800 <= addr < 0xE000:
                if addr & 0x0800:
                    # Update all mirrors, which keeps reading simple
                    offset = addr & 0x03FF
                    mem[0xC800 | offset] = value
                    mem[0xCC00 | offset] = value
                    mem[0xD800 | offset] = value
                    mem[0xDC00 | offset] = value
                if addr & 0x1000:
                    via_write(addr & 15, value)
                    if self.banks is not None and addr & 13 == 0:
                        self._select_bank()      # ORB or DDRB changed
            elif cart_ram and 0x2000 <= addr < 0x2800:
                mem[addr] = value
        return read, write

    def _select_bank(self):
        """PB6 selects the bank; as an input the line is pulled high."""
        if self.banks is None:
            return
        via = self.via
        bank = via.orb >> 6 & 1 if via.ddrb & 0x40 else 1
        if bank != self.bank:
            self.bank = bank
            self.mem[0:0x8000] = self.banks[bank]

    # ----- ports of the VIA ----------------------------------------------
    def _read_port_a(self):
        if self.via.orb & 0x18 == 0x08:          # the sound chip answers
            return self.psg[self.psg_select]
        return self.via.ora

    def _read_port_b(self):
        """PB5: is the joystick axis above the DAC value? Unused pins are high."""
        axis = self.pots[(self.via.orb >> 1) & 3]
        return 0xDF | (0x20 if axis > self.via.ora ^ 0x80 else 0)

    def _write_port_a(self, value):
        self.beam.sample()
        self._update_sound()

    def _write_port_b(self, value):
        self.beam.sample()
        self._update_sound()

    def _log_sound(self, reg, value):
        # On a write to port A or B, via.clock is always up to date
        self.sound_log.append((self.via.clock, reg, value))

    def _update_sound(self):
        mode = self.via.orb & 0x18               # BDIR and BC1
        if mode == 0x18:
            if self.via.ora < 16:
                self.psg_select = self.via.ora
        elif mode == 0x10 and self.psg_select != 14:
            self.psg[self.psg_select] = self.via.ora
            if self.sound_log is not None:
                self._log_sound(self.psg_select, self.via.ora)
        # Multiplexer at 3: the DAC drives the speaker directly
        if self.via.orb & 7 == 6 and self.sound_log is not None:
            dac = (self.via.ora ^ 0x80) - 0x80
            if dac != self.sound_dac:
                self.sound_dac = dac
                self._log_sound(16, dac)

    # ----- controls ------------------------------------------------------
    def set_button(self, number, pressed):
        """Buttons 1-4 are player 1, 5-8 are player 2."""
        bit = 1 << (number - 1)
        if pressed:
            self.psg[14] &= ~bit
        else:
            self.psg[14] |= bit

    def set_axis(self, axis, value):
        """Axis 0-3 (P1 X, P1 Y, P2 X, P2 Y); value from -1.0 to 1.0."""
        self.pots[axis] = max(0, min(255, int(round(128 + value * 127))))

    def set_pen(self, position):
        """Hold the light pen at (x, y) in screen coordinates, or None."""
        self.beam.pen = position
        self.via.watch_pen = position is not None

    def _pen_sees_beam(self):
        """The pen is connected to CA1 and to the FIRQ line of the CPU."""
        self.via.pulse_ca1()
        if not self.cpu.cc & 0x40:               # a masked pulse is lost
            self.cpu.firq = True

    # ----- execution -----------------------------------------------------
    def run(self, cycles):
        """Run at least `cycles` clock cycles; returns the actual number."""
        cpu, via = self.cpu, self.via
        step, advance = cpu.step, via.advance
        done = 0
        while done < cycles:
            cpu.irq = via.irq
            n = step()
            advance(n)
            done += n
        return done

    def run_frame(self):
        """Run until the frame is done; returns (cycles, lines).

        Games restart timer 2 at the start of every frame (Wait_Recal in the
        system ROM). Cutting there avoids splitting a frame in two. Many games
        take longer than 1/50 second to draw a frame. To keep sound and input
        going, this method returns after SLICE cycles, with None for the lines
        if the frame is not done yet; call it again to continue.
        """
        cpu, via = self.cpu, self.via
        step, advance = cpu.step, via.advance
        done = 0
        loads = self.frame_loads
        while done < SLICE:
            cpu.irq = via.irq
            n = step()
            advance(n)
            done += n
            if via.t2_loads != loads or not self.synced:
                loads = via.t2_loads
                if self.frame_ended(done):
                    return done, self.beam.take_lines()
        lines = self.beam.take_lines() if self.frame_ended(done) else None
        if lines is None:
            self.frame_done += done
        return done, lines

    def frame_ended(self, extra=0):
        """Is the frame done, `extra` cycles after `frame_done`?"""
        via = self.via
        done = self.frame_done + extra
        ended = done >= (MAX_FRAME if self.synced else FRAME_CYCLES)
        if ended:
            self.synced = False
        if via.t2_loads != self.frame_loads:
            self.frame_loads = via.t2_loads
            # Within a frame, a second start soon after the first is ignored
            if via.t2c > 0x3000 and (done > FRAME_CYCLES // 3
                                     or not self.synced):
                ended = self.synced = True
        if ended:
            self.frame_done = 0
            via.flush()
        return ended

    def take_sound(self):
        """Return (changes, clock) since the previous call, for PSG.render()."""
        self.via.flush()
        events, self.sound_log = self.sound_log or [], []
        return events, self.via.clock

    def read16(self, addr):
        return (self.mem[addr] << 8) | self.mem[addr + 1]


def main():
    parser = argparse.ArgumentParser(
        description="Start the system ROM without a window.")
    parser.add_argument("--rom", type=pathlib.Path, default=DEFAULT_ROM)
    parser.add_argument("--cart", type=pathlib.Path)
    parser.add_argument("--frames", type=int, default=200)
    args = parser.parse_args()
    try:
        vec = Vectrex(args.rom.read_bytes(),
                      args.cart.read_bytes() if args.cart else b"")
    except (OSError, ValueError) as err:
        sys.exit("Error: %s" % err)

    for frame in range(args.frames):
        vec.run(FRAME_CYCLES)
        lines = vec.beam.take_lines()
    cpu = vec.cpu
    print("After %d x %d cycles:" % (args.frames, FRAME_CYCLES))
    print("  PC=%04X S=%04X U=%04X X=%04X Y=%04X A=%02X B=%02X DP=%02X CC=%02X"
          % (cpu.pc, cpu.s, cpu.u, cpu.x, cpu.y, cpu.a, cpu.b, cpu.dp, cpu.cc))
    print("  frame counter of the ROM: %d" % vec.read16(VEC_LOOP_COUNT))
    print("  lines in the last frame : %d" % len(lines))
    print("  sound registers         : %s"
          % " ".join("%02X" % r for r in vec.psg[:14]))


if __name__ == "__main__":
    main()
