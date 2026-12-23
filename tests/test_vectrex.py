# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the VIA, the beam and the memory map.

The tests with the real system ROM are skipped if rom.dat is missing.
"""
import random
import unittest

from pyvecx.vectrex import DEFAULT_ROM, FRAME_CYCLES, UNUSED, VEC_LOOP_COUNT, Vectrex
from pyvecx.via6522 import (VIA6522, INT_SR, INT_T1, INT_T2, ORB, ORA, DDRB, T1CL,
                     T1CH, T1LL, T2CL, T2CH, SR, ACR, PCR, IFR, IER)


class VIATest(unittest.TestCase):
    def setUp(self):
        self.via = VIA6522(lambda: 0x5A, lambda: 0xFF,
                           lambda v: None, lambda v: None)
        self.trace = []

    def record(self, signal):
        """Record an output, 1 value per cycle (after via.flush())."""
        self.via.on_segment = lambda k: self.trace.extend(
            [getattr(self.via, signal)] * k)

    def test_t1_one_shot(self):
        via = self.via
        via.write(ACR, 0x80)
        via.write(T1CL, 10)
        via.write(T1CH, 0)
        self.assertEqual(via.pb7, 0)
        via.advance(10)
        self.assertEqual((via.pb7, via.read(IFR) & INT_T1), (0, 0))
        via.advance(1)
        self.assertEqual((via.pb7, via.read(IFR) & INT_T1), (0x80, INT_T1))
        via.read(T1CL)
        self.assertEqual(via.read(IFR), 0)
        via.advance(0x20000)                     # keeps counting, no second IRQ
        self.assertEqual(via.read(IFR), 0)

    def test_t1_free_run_square_wave(self):
        via = self.via
        self.record("pb7")
        via.write(ACR, 0xC0)
        via.write(T1LL, 3)
        via.write(T1CH, 0)
        via.advance(18)
        via.flush()
        self.assertEqual(self.trace, [0] * 3 + [0x80] * 5 + [0] * 5 + [0x80] * 5)

    def test_t2_interrupt(self):
        via = self.via
        via.write(IER, 0x80 | INT_T2)
        via.write(T2CL, 0x30)
        via.write(T2CH, 0x75)                    # 30000 cycles
        via.advance(30000)
        self.assertFalse(via.irq)
        via.advance(1)
        self.assertTrue(via.irq)
        self.assertEqual(via.read(IFR), 0x80 | INT_T2)
        via.write(IFR, INT_T2)
        self.assertFalse(via.irq)

    def test_ier(self):
        self.via.write(IER, 0xE4)
        self.via.write(IER, 0x40)
        self.assertEqual(self.via.read(IER), 0xA4)

    def test_shift_out(self):
        via = self.via
        self.record("cb2")
        via.write(ACR, 0x18)
        via.write(SR, 0b10110010)
        via.advance(20)
        via.flush()
        # 2 cycles per bit, after 1 cycle of lead-in; the last bit remains
        self.assertEqual(self.trace, [0] + [1, 1, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0,
                                            1, 1, 0, 0] + [0] * 3)
        self.assertEqual(via.sr, 0b10110010)
        self.assertTrue(via.read(IFR) & INT_SR)

    def test_ca2_cb2_levels_and_pulse(self):
        via = self.via
        via.write(PCR, 0xCC)
        self.assertEqual((via.ca2, via.cb2), (0, 0))
        via.write(PCR, 0xEE)
        self.assertEqual((via.ca2, via.cb2), (1, 1))
        self.record("ca2")
        via.write(PCR, 0x0A)
        via.write(ORA, 0)
        via.advance(4)
        via.flush()
        self.assertEqual(self.trace, [0, 1, 1, 1])

    def test_port_b_direction(self):
        self.via.write(DDRB, 0x9F)
        self.via.write(ORB, 0x81)
        self.assertEqual(self.via.read(ORB), 0xE1)

    def test_batching_equals_single_cycles(self):
        """advance(n) must equal n times advance(1) exactly."""
        rng = random.Random(6522)
        for _ in range(300):
            runs = []
            ops = []
            for _ in range(40):
                reg = rng.randrange(16)
                value = rng.choice((0, 1, 3, 0x18, 0x98, 0xC0, 0xCE,
                                    rng.randrange(256)))
                if reg in (T1CH, T2CH, T1CH + 2):
                    value &= rng.choice((0, 0, 1, 255))
                ops.append((rng.random() < 0.3, reg, value, rng.randrange(1, 60)))
            for single in (False, True):
                self.setUp()
                via, out, trace = self.via, [], []
                via.on_segment = lambda k: trace.extend(
                    [(via.pb7, via.ca2, via.cb2)] * k)
                for is_read, reg, value, n in ops:
                    if is_read:
                        out.append(via.read(reg))
                    else:
                        via.write(reg, value)
                    for _ in range(n if single else 1):
                        via.advance(1 if single else n)
                    out.append((via.irq, via.ifr, via.t1c, via.t2c, via.sr))
                via.flush()
                runs.append((out, trace))
            self.assertEqual(runs[0], runs[1])


class BeamTest(unittest.TestCase):
    def setUp(self):
        rom = bytearray(0x2000)
        rom[0x1FFE:] = b"\xE0\x00"
        self.vec = Vectrex(rom)
        self.via, self.beam = self.vec.via, self.vec.beam
        self.beam.delays = (0, 0, 0, 0)
        self.via.write(DDRB, 0x9F)
        self.via.write(ACR, 0x80)                # timer 1 drives the ramp
        self.sample(0, 0x82)                     # zero reference
        self.sample(0x7F, 0x84)                  # brightness

    def sample(self, value, mux):
        self.via.write(ORA, value)
        self.via.write(ORB, mux)
        self.via.write(ORB, mux | 1)

    def move(self, x, y, cycles):
        self.sample(y & 0xFF, 0x80)
        self.via.write(ORA, x & 0xFF)
        self.via.write(T1CL, cycles)
        self.via.write(T1CH, 0)
        self.via.advance(cycles + 1)

    def test_line_and_zero(self):
        self.via.write(PCR, 0xCE)                # beam off
        self.move(10, -20, 100)
        self.via.write(PCR, 0xEE)                # beam on
        self.move(-30, 40, 50)
        self.via.write(PCR, 0xCC)                # off, and back to the centre
        self.via.advance(5)
        self.via.flush()
        lines = [l for l in self.beam.take_lines() if l[:2] != l[2:4]]
        self.assertEqual(lines, [(1000, -2000, -500, 0, 127)])
        self.assertEqual((self.beam.x, self.beam.y), (0, 0))

    def test_line_is_not_cut_by_unrelated_writes(self):
        self.via.write(PCR, 0xEE)
        self.sample(0, 0x80)
        self.via.write(ORA, 5)
        self.via.write(T1CL, 40)
        self.via.write(T1CH, 0)
        self.via.advance(20)
        self.via.write(ORB, 0x81)
        self.via.advance(30)
        self.via.flush()
        lines = [l for l in self.beam.take_lines() if l[:2] != l[2:4]]
        self.assertEqual(lines, [(0, 0, 200, 0, 127)])

    def test_analog_delays(self):
        """Movement lags 11 cycles to start and 14 to stop; the beam does not."""
        self.beam.delays = (11, 11, 14, 5)
        self.via.write(PCR, 0xEE)
        self.move(10, 0, 100)                    # 101 cycles
        self.via.write(PCR, 0xCE)                # beam off: the line is cut short
        self.via.advance(50)
        self.via.flush()
        lines = [l for l in self.beam.take_lines() if l[:2] != l[2:4]]
        self.assertEqual(lines, [(0, 0, 900, 0, 127)])
        self.assertEqual(self.beam.x, 1030)      # 100 + 14 - 11 cycles
        self.via.write(PCR, 0xCC)
        self.via.advance(5)
        self.via.flush()
        self.assertEqual(self.beam.x, 1030)
        self.via.advance(1)
        self.via.flush()
        self.assertEqual(self.beam.x, 0)

    def test_64k_bank_switching(self):
        rom = bytearray(0x2000)
        rom[0x1FFE:] = b"\xE0\x00"
        vec = Vectrex(rom, b"\x01" * 0x8000 + b"\x02" * 0x8000)
        self.assertEqual(vec.cpu.read(0x1234), 2)    # PB6 is an input: high
        vec.cpu.write(0xD000, 0x00)
        vec.cpu.write(0xD002, 0xDF)
        self.assertEqual(vec.cpu.read(0x1234), 1)
        vec.cpu.write(0xD000, 0x40)
        self.assertEqual(vec.cpu.read(0x1234), 2)

    def test_light_pen(self):
        self.vec.set_pen((1000, 300))
        self.via.write(PCR, 0xEE)
        self.move(10, 0, 60)                     # line from x = 0 to 600
        self.via.read(ORA)
        self.assertEqual(self.via.read(IFR) & 0x02, 0)
        self.move(10, 0, 60)                     # and on to 1210
        self.assertEqual(self.via.read(IFR) & 0x02, 0x02)
        self.via.read(ORA)                       # clears the flag
        self.assertEqual(self.via.read(IFR) & 0x02, 0)

    def test_light_pen_pulses_firq(self):
        self.vec.set_pen((300, 0))
        self.via.write(PCR, 0xEE)
        self.vec.cpu.cc = 0x40
        self.move(10, 0, 60)
        self.assertFalse(self.vec.cpu.firq)      # masked, so lost
        self.vec.cpu.cc = 0
        self.vec.set_pen((900, 0))
        self.move(10, 0, 60)
        self.assertTrue(self.vec.cpu.firq)

    def test_dot(self):
        self.via.write(PCR, 0xEE)
        self.via.advance(30)
        self.via.write(PCR, 0xCE)
        self.assertEqual(self.beam.take_lines(), [(0, 0, 0, 0, 127)])


class FrameTest(unittest.TestCase):
    """A loop that restarts timer 2 and then waits a given time."""

    def frames(self, delay, count=6):
        # LDX #$D000; loop: LDD #$3075; STD 8,X; LDY #delay; LEAY -1,Y; BNE; BRA
        code = bytes.fromhex("8ED000CC3075ED08108E%04X313F26FC20F1" % delay)
        vec = Vectrex(bytes(0x2000), code)
        return [vec.run_frame() for _ in range(count)], vec

    def test_long_frames_are_not_split(self):
        for delay, length in ((3750, 30000), (6250, 50000), (11250, 90000)):
            result, vec = self.frames(delay, 40)
            total, lengths = 0, []
            for cycles, lines in result:
                self.assertLessEqual(cycles, 36010)      # sound keeps going
                total += cycles
                if lines is not None:
                    lengths.append(total)
                    total = 0
            for cycles in lengths[3:]:
                self.assertAlmostEqual(cycles, length, delta=100)

    def test_without_timer_a_frame_is_one_fiftieth_second(self):
        vec = Vectrex(bytes(0x2000), b"\x20\xFE")
        for cycles, lines in [vec.run_frame() for _ in range(5)]:
            self.assertAlmostEqual(cycles, FRAME_CYCLES, delta=10)
            self.assertEqual(lines, [])


class MemoryTest(unittest.TestCase):
    def setUp(self):
        rom = bytearray(0x2000)
        rom[0x1FFE:] = b"\xE0\x00"
        self.vec = Vectrex(rom, b"\x11\x22\x33")
        self.read, self.write = self.vec.cpu.read, self.vec.cpu.write

    def test_animaction_ram(self):
        self.write(0x2345, 0x42)
        self.write(0x2800, 0x42)
        self.assertEqual((self.read(0x2345), self.read(0x2800)), (0x42, UNUSED))
        big = Vectrex(bytes(0x2000), bytes(0x4000))
        big.cpu.write(0x2345, 0x42)
        self.assertEqual(big.cpu.read(0x2345), 0)

    def test_ram_mirrors(self):
        self.write(0xC812, 0x42)
        for addr in (0xC812, 0xCC12, 0xD812, 0xDC12):
            self.assertEqual(self.read(addr), 0x42)

    def test_rom_and_cartridge_are_read_only(self):
        self.write(0x0001, 0xAA)
        self.write(0xE000, 0xAA)
        self.assertEqual((self.read(1), self.read(0xE000)), (0x22, 0))
        self.assertEqual((self.read(3), self.read(0x9000)), (UNUSED, UNUSED))

    def test_via_mirrors_and_shared_write(self):
        self.write(0xD7F3, 0x55)
        self.assertEqual(self.read(0xD003), 0x55)
        self.write(0xD803, 0x66)                 # RAM and VIA at once
        self.assertEqual((self.read(0xD003), self.read(0xC803)), (0x66, 0x66))

    def test_psg_registers_and_buttons(self):
        def bus(value, mode):
            self.write(0xD001, value)
            self.write(0xD000, mode)
            self.write(0xD000, 0)
        bus(8, 0x18)
        bus(0x0F, 0x10)
        self.assertEqual(self.vec.psg[8], 0x0F)
        self.vec.set_button(4, True)
        bus(14, 0x18)
        self.write(0xD000, 0x08)
        self.assertEqual(self.read(0xD001), 0xF7)

    def test_joystick_comparator(self):
        self.write(0xD002, 0x9F)
        self.vec.set_axis(1, 0.5)                # axis 1 = 128 + 64
        self.write(0xD000, 0x02)
        for dac, higher in ((0x00, True), (0x3F, True), (0x40, False),
                            (0x80, True)):
            self.write(0xD001, dac)              # the DAC is signed
            self.assertEqual(bool(self.read(0xD000) & 0x20), higher)

    def test_wrong_sizes(self):
        self.assertRaises(ValueError, Vectrex, bytes(100))
        self.assertRaises(ValueError, Vectrex, bytes(0x2000), bytes(0x10001))


@unittest.skipUnless(DEFAULT_ROM.exists(), "rom.dat is missing")
class BootTest(unittest.TestCase):
    def test_rom_boots_and_draws_frames(self):
        vec = Vectrex(DEFAULT_ROM.read_bytes())
        vec.run(100 * FRAME_CYCLES)
        first = vec.read16(VEC_LOOP_COUNT)
        vec.run(50 * FRAME_CYCLES)
        self.assertGreater(first, 0)
        self.assertAlmostEqual(vec.read16(VEC_LOOP_COUNT) - first, 50, delta=2)
        self.assertEqual(vec.cpu.dp, 0xD0)
        cycles, lines = vec.run_frame()
        cycles, lines = vec.run_frame()
        self.assertAlmostEqual(cycles, FRAME_CYCLES, delta=300)
        self.assertGreater(len(lines), 20)

    def test_shape_in_unused_memory_is_empty(self):
        """The bug with the fireball mines of Mine Storm."""
        vec = Vectrex(DEFAULT_ROM.read_bytes())
        vec.run(100 * FRAME_CYCLES)
        cpu = vec.cpu
        cpu.dp, cpu.b, cpu.x = 0xD0, 0x10, 0x3408
        cpu.push16(0x1234)
        cpu.pc = 0xF40E                          # Draw_VLp
        for step in range(500):
            if cpu.pc == 0x1234:
                return
            vec.run(1)
        self.fail("still drawing")


if __name__ == "__main__":
    unittest.main()
