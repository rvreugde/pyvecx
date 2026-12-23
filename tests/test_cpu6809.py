# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the 6809 core. Run with: python3 -m unittest -v"""
import unittest

from pyvecx.cpu6809 import (CPU6809, IllegalOpcode, OPS, OPS10, OPS11, op_illegal,
                     UNDOCUMENTED,
                     CC_C, CC_V, CC_Z, CC_N, CC_I, CC_H, CC_F, CC_E)

START = 0x1000


class CPUTest(unittest.TestCase):
    def setUp(self):
        self.mem = bytearray(65536)
        self.mem[0xFFFE:0x10000] = START.to_bytes(2, "big")
        self.cpu = CPU6809(self.mem.__getitem__, self.mem.__setitem__)
        self.cpu.reset()
        self.cpu.s = 0x8000

    def execute(self, code, steps=1):
        """Put hex code at START and run it; returns the cycles."""
        data = bytes.fromhex(code)
        self.mem[START:START + len(data)] = data
        self.cpu.pc = START
        return sum(self.cpu.step() for _ in range(steps))

    def flags(self, *expected):
        """Check C, V, Z and N."""
        self.assertEqual(self.cpu.cc & 0x0F, sum(expected))

    # --- start-up --------------------------------------------------------
    def test_reset(self):
        self.assertEqual(self.cpu.pc, START)
        self.assertEqual(self.cpu.cc, CC_I | CC_F)

    def test_opcode_count(self):
        """The 6809 has 221 + 38 + 9 = 268 opcodes, plus the 2 prefixes."""
        count = [sum(f is not op_illegal for f in t) for t in (OPS, OPS10, OPS11)]
        count[0] -= len(UNDOCUMENTED)
        self.assertEqual(count, [221 + 2, 38, 9])

    def test_illegal_opcode(self):
        with self.assertRaises(IllegalOpcode):
            self.execute("14")

    def test_undocumented_opcodes(self):
        cpu = self.cpu
        self.assertEqual({op for op in range(256) if OPS[op] is op_illegal},
                         {0x14, 0x15, 0xCD})
        cpu.a, cpu.cc = 1, 0
        self.execute("42")                       # XNCA: NEG or COM
        self.assertEqual((cpu.a, cpu.cc & CC_C), (0xFF, CC_C))
        self.execute("42")
        self.assertEqual(cpu.a, 0)
        cpu.a = 5
        self.execute("4E")                       # CLRA that keeps carry
        self.assertEqual(cpu.a, 0)
        self.flags(CC_Z, CC_C)
        self.assertEqual(self.execute("87E2"), 2)
        self.assertEqual((cpu.pc, cpu.a), (START + 2, 0))
        cpu.x = 0x1234
        self.assertEqual(self.execute("8F5678"), 3)
        self.assertEqual(self.mem[START:START + 3].hex(), "8f5634")
        cpu.b = 7
        self.execute("1050")                     # needless prefix before NEGB
        self.assertEqual((cpu.pc, cpu.b), (START + 2, 0xF9))
        cpu.cc = CC_F | CC_Z
        self.execute("18FF")
        self.assertEqual((cpu.cc, cpu.pc), (CC_E | CC_N | CC_V, START + 1))

    # --- loading and storing ---------------------------------------------
    def test_lda_modes(self):
        self.mem[0x2034] = 0x80
        self.assertEqual(self.execute("8600"), 2)
        self.flags(CC_Z)
        self.cpu.dp = 0x20
        self.assertEqual(self.execute("9634"), 4)
        self.assertEqual(self.cpu.a, 0x80)
        self.flags(CC_N)
        self.assertEqual(self.execute("B62034"), 5)

    def test_std_ldy(self):
        self.cpu.a, self.cpu.b = 0x12, 0x34
        self.assertEqual(self.execute("FD3000"), 6)
        self.assertEqual(self.execute("10BE3000"), 7)
        self.assertEqual(self.cpu.y, 0x1234)

    # --- arithmetic ------------------------------------------------------
    def test_add_overflow_and_half_carry(self):
        self.cpu.a = 0x7F
        self.execute("8B01")
        self.assertEqual(self.cpu.a, 0x80)
        self.flags(CC_N, CC_V)
        self.assertTrue(self.cpu.cc & CC_H)

    def test_sub_borrow(self):
        self.cpu.b = 0x00
        self.execute("C001")
        self.assertEqual(self.cpu.b, 0xFF)
        self.flags(CC_N, CC_C)

    def test_addd_subd(self):
        self.cpu.a, self.cpu.b = 0xFF, 0xFF
        self.assertEqual(self.execute("C30001"), 4)
        self.assertEqual((self.cpu.a, self.cpu.b), (0, 0))
        self.flags(CC_Z, CC_C)
        self.execute("830001")
        self.assertEqual((self.cpu.a, self.cpu.b), (0xFF, 0xFF))
        self.flags(CC_N, CC_C)

    def test_mul(self):
        self.cpu.a, self.cpu.b = 0x0C, 0x64
        self.assertEqual(self.execute("3D"), 11)
        self.assertEqual((self.cpu.a << 8) | self.cpu.b, 1200)
        self.assertTrue(self.cpu.cc & CC_C)       # bit 7 of B

    def test_daa_all_bcd_sums(self):
        for i in range(100):
            for j in range(100):
                self.cpu.a = i // 10 << 4 | i % 10
                bcd = j // 10 << 4 | j % 10
                self.execute("8B%02X19" % bcd, 2)
                total = i + j
                self.assertEqual(self.cpu.a, total % 100 // 10 << 4 | total % 10)
                self.assertEqual(self.cpu.cc & CC_C, total // 100)

    # --- indexed addressing ----------------------------------------------
    def test_indexed_modes(self):
        cases = [                        # code, cycles, address
            ("A684", 4, 0x3000),         # LDA ,X
            ("A61F", 5, 0x2FFF),         # LDA -1,X
            ("A68880", 5, 0x2F80),       # LDA -128,X
            ("A6890100", 8, 0x3100),     # LDA $100,X
            ("A685", 5, 0x3005),         # LDA B,X
            ("A68B", 8, 0x3105),         # LDA D,X
            ("A68C10", 5, START + 0x13),  # LDA $10,PC
            ("A68D0100", 9, START + 0x104),  # LDA $100,PC
        ]
        for code, cycles, addr in cases:
            with self.subTest(code=code):
                self.mem[START:START + 0x200] = bytes(0x200)
                self.cpu.x, self.cpu.a, self.cpu.b = 0x3000, 0x01, 0x05
                self.mem[addr] = 0x5A
                self.assertEqual(self.execute(code), cycles)
                self.assertEqual(self.cpu.a, 0x5A)
                self.mem[addr] = 0

    def test_auto_increment_and_indirect(self):
        self.cpu.x = 0x3000
        self.mem[0x3000:0x3002] = b"\x40\x00"
        self.mem[0x4000] = 0x77
        self.assertEqual(self.execute("A691"), 10)   # LDA [,X++]
        self.assertEqual((self.cpu.a, self.cpu.x), (0x77, 0x3002))
        self.assertEqual(self.execute("AE83"), 8)    # LDX ,--X
        self.assertEqual(self.cpu.x, 0x4000)
        self.assertEqual(self.execute("A69F3000"), 9)  # LDA [$3000]
        self.assertEqual(self.cpu.a, 0x77)

    def test_lea_flags(self):
        self.cpu.x = 1
        self.execute("301F")                         # LEAX -1,X
        self.flags(CC_Z)

    # --- branches --------------------------------------------------------
    def test_branches(self):
        self.cpu.cc = CC_Z
        self.assertEqual(self.execute("27FE"), 3)
        self.assertEqual(self.cpu.pc, START)
        self.assertEqual(self.execute("10270100"), 6)   # taken
        self.assertEqual(self.cpu.pc, START + 0x104)
        self.assertEqual(self.execute("10260100"), 5)   # not taken

    def test_signed_and_unsigned_compare(self):
        for a, m in ((0x80, 0x7F), (0x7F, 0x80), (5, 5), (0, 0xFF)):
            sa, sm = (a ^ 0x80) - 0x80, (m ^ 0x80) - 0x80
            for op, taken in ((0x22, a > m), (0x23, a <= m), (0x24, a >= m),
                              (0x25, a < m), (0x2C, sa >= sm), (0x2D, sa < sm),
                              (0x2E, sa > sm), (0x2F, sa <= sm)):
                self.cpu.a = a
                self.execute("81%02X%02X10" % (m, op), 2)
                self.assertEqual(self.cpu.pc, START + (0x14 if taken else 4))

    def test_jsr_rts(self):
        self.mem[0x2000] = 0x39
        self.assertEqual(self.execute("BD2000"), 8)
        self.assertEqual(self.cpu.step(), 5)
        self.assertEqual((self.cpu.pc, self.cpu.s), (START + 3, 0x8000))

    # --- stack and registers ---------------------------------------------
    def test_push_pull(self):
        c = self.cpu
        c.a, c.b, c.dp, c.x, c.y, c.u, c.cc = 1, 2, 3, 0x405, 0x607, 0x809, 0x50
        self.assertEqual(self.execute("34FF"), 17)
        self.assertEqual(self.mem[0x7FF4:0x8000].hex(),
                         "50010203040506070809" + "1002")
        c.a = c.b = c.dp = c.x = c.y = c.u = c.cc = 0
        self.assertEqual(self.execute("357F"), 15)
        self.assertEqual((c.a, c.b, c.dp, c.x, c.y, c.u, c.cc),
                         (1, 2, 3, 0x405, 0x607, 0x809, 0x50))

    def test_exg_tfr(self):
        self.cpu.x, self.cpu.y = 0x1111, 0x2222
        self.assertEqual(self.execute("1E12"), 8)
        self.assertEqual((self.cpu.x, self.cpu.y), (0x2222, 0x1111))
        self.cpu.a = 0xD0
        self.assertEqual(self.execute("1F8B"), 6)
        self.assertEqual(self.cpu.dp, 0xD0)

    # --- interrupts ------------------------------------------------------
    def test_irq_and_rti(self):
        self.mem[0xFFF8:0xFFFA] = b"\x20\x00"
        self.mem[0x2000] = 0x3B
        self.cpu.cc, self.cpu.x = 0, 0x1234
        self.cpu.irq = True
        self.assertEqual(self.execute("12"), 19)
        self.assertEqual(self.cpu.pc, 0x2000)
        self.assertEqual(self.cpu.cc, CC_E | CC_I)
        self.cpu.irq, self.cpu.x = False, 0
        self.assertEqual(self.cpu.step(), 15)
        self.assertEqual((self.cpu.pc, self.cpu.x, self.cpu.s),
                         (START, 0x1234, 0x8000))

    def test_irq_masked(self):
        self.cpu.irq = True
        self.assertEqual(self.execute("12"), 2)

    def test_firq_stacks_only_cc_and_pc(self):
        self.mem[0xFFF6:0xFFF8] = b"\x20\x00"
        self.cpu.cc, self.cpu.firq = 0, True
        self.assertEqual(self.execute("12"), 10)
        self.assertEqual((self.cpu.pc, self.cpu.s), (0x2000, 0x7FFD))
        self.assertEqual(self.cpu.cc, CC_I | CC_F)

    def test_cwai(self):
        self.mem[0xFFF8:0xFFFA] = b"\x20\x00"
        self.assertEqual(self.execute("3CEF"), 20)
        self.cpu.step()
        self.assertEqual(self.cpu.pc, START + 2)      # still waiting
        self.cpu.irq = True
        self.cpu.step()
        self.assertEqual((self.cpu.pc, self.cpu.s), (0x2000, 0x8000 - 12))

    def test_sync_masked_interrupt_continues(self):
        self.execute("1312")
        self.cpu.step()
        self.assertEqual(self.cpu.pc, START + 1)
        self.cpu.irq = True
        self.cpu.step()
        self.assertEqual(self.cpu.pc, START + 2)


if __name__ == "__main__":
    unittest.main()
