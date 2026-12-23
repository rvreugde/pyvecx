# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the disassembler and the debugger."""
import unittest

from pyvecx import i18n, symbols
from pyvecx.cpu6809 import OPS, OPS10, OPS11, op_illegal
from pyvecx.debugger import Debugger
from pyvecx.disasm import PAGE0, PAGE1, PAGE2, disassemble, previous
from pyvecx.vectrex import Vectrex

try:
    from pyvecx import debugpanel
except ImportError:
    debugpanel = None

#   0000 CLRA / 0001 JSR $0010 / 0004 INCA / 0005 STA $C880 / 0008 BRA $0001
#   0010 PSHS B / 0012 LDB #5 / 0014 PULS B,PC
PROGRAM = bytes.fromhex("4FBD00104CB7C88020F7").ljust(16, b"\x12") + \
    bytes.fromhex("3404C6053584")


class DisasmTest(unittest.TestCase):
    def check(self, code, text, **options):
        data = bytes.fromhex(code)
        length, result = disassemble(lambda a: data[a - 0x100], 0x100, **options)
        self.assertEqual((length, " ".join(result.split())), (len(data), text))

    def test_same_opcodes_as_cpu(self):
        for page, ops in ((PAGE0, OPS), (PAGE1, OPS10), (PAGE2, OPS11)):
            known = {i for i in range(256) if ops[i] is not op_illegal}
            self.assertEqual(set(page), known - ({0x10, 0x11} if ops is OPS
                                                 else set()))

    def test_operands(self):
        for code, text in (("8612", "LDA #$12"), ("10CE1234", "LDS #$1234"),
                           ("A61F", "LDA -$01,X"), ("EC9912FF", "LDD [$12FF,X]"),
                           ("A6E1", "LDA ,S++"), ("A68D0010", "LDA $0114,PCR"),
                           ("6E9F1234", "JMP [$1234]"), ("20FE", "BRA $0100"),
                           ("1027FFFC", "LBEQ $0100"), ("1F8B", "TFR A,DP"),
                           ("3476", "PSHS A,B,X,Y,U"), ("14", "FCB $14"),
                           ("8712", "STA* #$12")):
            self.check(code, text)

    def test_symbols(self):
        self.check("BDF192", "JSR Wait_Recal", symbols=symbols.NAMES)
        self.check("9705", "STA <VIA_t1_cnt_hi", symbols=symbols.NAMES, dp=0xD0)

    def test_parse_and_previous(self):
        self.assertEqual(symbols.parse("vec_loop_count"), 0xC825)
        self.assertEqual(symbols.parse(" $c825 "), 0xC825)
        for wrong in ("", "xyz", "12345", "-1"):
            self.assertRaises(ValueError, symbols.parse, wrong)
        read = PROGRAM.ljust(65536, b"\x12").__getitem__
        self.assertEqual(previous(read, 5), 4)


class DebuggerTest(unittest.TestCase):
    def setUp(self):
        rom = bytearray(0x2000)                  # reset vector $0000
        self.vec = Vectrex(rom, PROGRAM)
        self.vec.cpu.s = 0xCBEA
        self.debugger = Debugger(self.vec)
        self.debugger.stop()

    def run_until_stop(self):
        for _ in range(5):
            if self.debugger.running:
                self.debugger.run_frame()
        self.assertFalse(self.debugger.running)
        return self.vec.cpu.pc

    def test_step_into_over_and_out(self):
        d = self.debugger
        d.step_into()
        d.step_into()
        self.assertEqual(self.vec.cpu.pc, 0x10)
        d.step_into()                            # after PSHS: the stack is deeper
        d.step_out()
        self.assertEqual(self.run_until_stop(), 4)
        self.vec.cpu.pc = 1
        d.step_over()
        self.assertEqual(self.run_until_stop(), 4)
        d.step_over()                            # ordinary instruction
        self.assertEqual((self.vec.cpu.pc, d.running), (5, False))

    def test_breakpoint_and_resume(self):
        d = self.debugger
        d.toggle_breakpoint(0x12)
        for turn in range(1, 4):                 # 1 loop further each time
            d.resume()
            self.assertEqual(self.run_until_stop(), 0x12)
            self.assertEqual((d.reason, self.vec.cpu.a), ("breakpoint", turn - 1))

    def test_watch_sees_mirrored_writes(self):
        d = self.debugger
        original = self.vec.cpu.write
        d.toggle_watch(0xCC80)                   # mirror of $C880
        d.resume()
        self.assertEqual(self.run_until_stop(), 8)
        self.assertEqual(d.reason, "$C880 = $01, by $0005")
        d.toggle_watch(0xC880)
        self.assertIs(self.vec.cpu.write, original)

    def test_illegal_opcode_stops_on_the_spot(self):
        self.vec.mem[4] = 0x14
        self.debugger.resume()
        self.assertEqual(self.run_until_stop(), 4)
        self.assertTrue(self.debugger.reason.startswith("error"))

    def test_peek_has_no_side_effects(self):
        via = self.vec.via
        via.ifr = 0x60
        for addr in range(0xD000, 0xD010):
            self.debugger.peek(addr)
        self.assertEqual((via.ifr, via.sr_left), (0x60, 0))

    def test_same_result_as_without_debugger(self):
        other = Vectrex(bytes(0x2000), PROGRAM)
        other.cpu.s = 0xCBEA
        self.debugger.resume()
        for _ in range(3):
            self.assertEqual(self.debugger.run_frame(), other.run_frame())
        self.assertEqual(self.vec.mem, other.mem)


@unittest.skipIf(debugpanel is None, "pygame-ce is missing")
class PanelTest(unittest.TestCase):
    def test_draws_in_every_language(self):
        self.addCleanup(i18n.set_language, "en")
        panel = debugpanel.DebugPanel(Vectrex(bytes(0x2000), PROGRAM))
        target = debugpanel.pygame.Surface((panel.width, 820))
        for language in i18n.LANGUAGES:
            i18n.set_language(language)
            for line in debugpanel.HELP:
                self.assertLessEqual(len(i18n._(line)), debugpanel.COLUMNS)
            panel.debugger.running = True
            panel.draw(target)
            panel.debugger.stop()
            panel.follow()
            panel.draw(target)
            self.assertTrue(panel.rows)
            for key in debugpanel.PROMPTS:
                panel.prompt = (key, "C8")
                panel.draw(target)
            panel.prompt = None


if __name__ == "__main__":
    unittest.main()
