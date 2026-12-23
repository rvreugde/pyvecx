# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Disassembler for the 6809."""

INDEX_REGS = "XYUS"
REGISTERS = {0: "D", 1: "X", 2: "Y", 3: "U", 4: "S", 5: "PC",
             8: "A", 9: "B", 10: "CC", 11: "DP"}
RMW = {0x0: "NEG", 0x3: "COM", 0x4: "LSR", 0x6: "ROR", 0x7: "ASR", 0x8: "ASL",
       0x9: "ROL", 0xA: "DEC", 0xC: "INC", 0xD: "TST", 0xF: "CLR"}
BRANCHES = ("BRA BRN BHI BLS BCC BCS BNE BEQ BVC BVS BPL BMI BGE BLT BGT "
            "BLE").split()
# Opcodes $80-$FF: per low nibble the name for the A and B halves
ALU_A = "SUBA CMPA SBCA SUBD ANDA BITA LDA STA EORA ADCA ORA ADDA CMPX JSR LDX STX"
ALU_B = "SUBB CMPB SBCB ADDD ANDB BITB LDB STB EORB ADCB ORB ADDB LDD STD LDU STU"
SIXTEEN = {"SUBD", "ADDD", "CMPX", "LDX", "LDD", "LDU", "CMPD", "CMPY", "LDY",
           "LDS", "CMPU", "CMPS"}


def _tables():
    """One table per page: opcode -> (name, kind of operand)."""
    page0, page1, page2 = {}, {}, {}
    for low, name in RMW.items():
        for high, mode in ((0x00, "direct"), (0x60, "indexed"), (0x70, "extended")):
            page0[high | low] = (name, mode)
        page0[0x40 | low] = (name + "A", "none")
        page0[0x50 | low] = (name + "B", "none")
    for high, mode in ((0x00, "direct"), (0x60, "indexed"), (0x70, "extended")):
        page0[high | 0xE] = ("JMP", mode)
    for op, name in {0x12: "NOP", 0x13: "SYNC", 0x19: "DAA", 0x1D: "SEX",
                     0x39: "RTS", 0x3A: "ABX", 0x3B: "RTI", 0x3D: "MUL",
                     0x3F: "SWI"}.items():
        page0[op] = (name, "none")
    for op, name in {0x1A: "ORCC", 0x1C: "ANDCC", 0x3C: "CWAI"}.items():
        page0[op] = (name, "imm8")
    for op, name in {0x30: "LEAX", 0x31: "LEAY", 0x32: "LEAS", 0x33: "LEAU"}.items():
        page0[op] = (name, "indexed")
    page0.update({0x16: ("LBRA", "rel16"), 0x17: ("LBSR", "rel16"),
                  0x1E: ("EXG", "pair"), 0x1F: ("TFR", "pair"),
                  0x34: ("PSHS", "list_s"), 0x35: ("PULS", "list_s"),
                  0x36: ("PSHU", "list_u"), 0x37: ("PULU", "list_u")})
    for i, name in enumerate(BRANCHES):
        page0[0x20 | i] = (name, "rel8")
        if i:
            page1[0x20 | i] = ("L" + name, "rel16")
    modes = ("imm", "direct", "indexed", "extended")
    for i, mode in enumerate(modes):
        for base, names in ((0x80, ALU_A), (0xC0, ALU_B)):
            for low, name in enumerate(names.split()):
                if i == 0 and name[:2] == "ST":
                    continue
                kind = mode
                if i == 0:
                    kind = "imm16" if name in SIXTEEN else "imm8"
                page0[base | i << 4 | low] = (name, kind)
        kind = "imm16" if i == 0 else mode
        high = 0x80 | i << 4
        page1[high | 0x3], page1[high | 0xC] = ("CMPD", kind), ("CMPY", kind)
        page1[high | 0xE], page1[high | 0x4E] = ("LDY", kind), ("LDS", kind)
        page2[high | 0x3], page2[high | 0xC] = ("CMPU", kind), ("CMPS", kind)
        if i:
            page1[high | 0xF], page1[high | 0x4F] = ("STY", kind), ("STS", kind)
    page0[0x8D] = ("BSR", "rel8")
    page1[0x3F], page2[0x3F] = ("SWI2", "none"), ("SWI3", "none")

    # Undocumented instructions are marked with an asterisk
    for low, name in {0x1: "NEG", 0x2: "XNC", 0x5: "LSR", 0xB: "DEC"}.items():
        for high, mode in ((0x00, "direct"), (0x60, "indexed"),
                           (0x70, "extended")):
            page0[high | low] = (name + "*", mode)
        page0[0x40 | low] = (name + "A*", "none")
        page0[0x50 | low] = (name + "B*", "none")
    page0.update({0x4E: ("CLRA*", "none"), 0x5E: ("CLRB*", "none"),
                  0x18: ("X18*", "none"), 0x1B: ("NOP*", "none"),
                  0x38: ("ANDCC*", "imm8"), 0x3E: ("RES*", "none"),
                  0x87: ("STA*", "imm8"), 0xC7: ("STB*", "imm8"),
                  0x8F: ("STX*", "imm16"), 0xCF: ("STU*", "imm16")})
    return page0, page1, page2


PAGE0, PAGE1, PAGE2 = _tables()


def _signed(value, bits):
    return value - (1 << bits) if value >> (bits - 1) else value


def _offset(value):
    return "-$%02X" % -value if value < 0 else "$%02X" % value


def disassemble(read, addr, dp=None, symbols=None):
    """Return (length, text) of the instruction at addr.

    read(address) yields a byte without side effects. With dp (the direct page
    register) and symbols (address -> name), addresses are shown as names.
    """
    symbols = symbols or {}
    start = addr
    position = [addr]

    def byte():
        value = read(position[0] & 0xFFFF)
        position[0] += 1
        return value

    def word():
        high = byte()
        return high << 8 | byte()

    def name(value):
        value &= 0xFFFF
        return symbols.get(value) or "$%04X" % value

    def illegal():
        return 1, "FCB   $%02X" % read(start)

    op, table = byte(), PAGE0
    if op in (0x10, 0x11):
        table = PAGE1 if op == 0x10 else PAGE2
        op = byte()
    if op not in table:
        return illegal()
    mnemonic, mode = table[op]

    operand = ""
    if mode == "imm8":
        operand = "#$%02X" % byte()
    elif mode == "imm16":
        value = word()
        operand = "#" + name(value)
    elif mode == "direct":
        value = byte()
        full = None if dp is None else symbols.get(dp << 8 | value)
        operand = "<" + (full or "$%02X" % value)
    elif mode == "extended":
        operand = name(word())
    elif mode == "rel8":
        value = _signed(byte(), 8)
        operand = name(position[0] + value)
    elif mode == "rel16":
        value = word()
        operand = name(position[0] + value)
    elif mode == "pair":
        value = byte()
        if value >> 4 not in REGISTERS or value & 15 not in REGISTERS:
            return illegal()
        operand = "%s,%s" % (REGISTERS[value >> 4], REGISTERS[value & 15])
    elif mode in ("list_s", "list_u"):
        value = byte()
        other = "U" if mode == "list_s" else "S"
        names = ("CC", "A", "B", "DP", "X", "Y", other, "PC")
        operand = ",".join(n for i, n in enumerate(names) if value >> i & 1)
    elif mode == "indexed":
        post = byte()
        reg = INDEX_REGS[post >> 5 & 3]
        if not post & 0x80:
            operand = "%s,%s" % (_offset(_signed(post & 0x1F, 5)), reg)
        else:
            low = post & 15
            simple = {0: ",%s+", 1: ",%s++", 2: ",-%s", 3: ",--%s", 4: ",%s",
                      5: "B,%s", 6: "A,%s", 11: "D,%s"}
            if low in simple:
                operand = simple[low] % reg
            elif low == 8:
                operand = "%s,%s" % (_offset(_signed(byte(), 8)), reg)
            elif low == 9:
                operand = "%s,%s" % (name(word()), reg)
            elif low == 12:
                value = _signed(byte(), 8)
                operand = "%s,PCR" % name(position[0] + value)
            elif low == 13:
                value = word()
                operand = "%s,PCR" % name(position[0] + value)
            elif low == 15 and post & 0x10:
                operand = name(word())
            else:
                return illegal()
            if post & 0x10:
                operand = "[%s]" % operand
    text = "%-5s %s" % (mnemonic, operand) if operand else mnemonic
    return position[0] - start, text


def previous(read, addr):
    """Find the start of the instruction before addr (a good guess)."""
    for back in range(16, 0, -1):
        position = addr - back
        last = position
        while position < addr:
            last = position
            position += disassemble(read, position & 0xFFFF)[0]
        if position == addr:
            return last & 0xFFFF
    return (addr - 1) & 0xFFFF
