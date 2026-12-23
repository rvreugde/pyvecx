# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Motorola 6809 CPU core for PyVecx.

Pure Python without external modules, so it runs on CPython and PyPy.

Some games use opcodes that Motorola never documented. They work here as on
the real chip, as far as known; see the section "Undocumented instructions".

Usage:
    cpu = CPU6809(read, write)   # read(address) -> byte, write(address, byte)
    cpu.reset()
    cycles = cpu.step()          # runs 1 instruction (or interrupt)
"""

from pyvecx.i18n import _

# Bits of the condition code register
CC_C, CC_V, CC_Z, CC_N = 0x01, 0x02, 0x04, 0x08
CC_I, CC_H, CC_F, CC_E = 0x10, 0x20, 0x40, 0x80

# Negative/zero flags precomputed for all bytes
NZ8 = [(CC_Z if v == 0 else 0) | (CC_N if v & 0x80 else 0) for v in range(256)]


class IllegalOpcode(Exception):
    """Opcode that would lock up a real 6809."""


class CPU6809:
    __slots__ = ("read", "write", "a", "b", "x", "y", "u", "s", "pc", "dp",
                 "cc", "cycles", "irq", "firq", "nmi", "waiting", "nmi_armed")

    def __init__(self, read, write):
        self.read = read
        self.write = write
        self.a = self.b = self.x = self.y = self.u = self.s = 0
        self.pc = self.dp = 0
        self.cc = CC_I | CC_F
        self.cycles = 0          # cycles of the current instruction
        self.irq = False         # level-sensitive interrupt line
        self.firq = False        # a pulse, cleared once it is handled
        self.nmi = False         # edge-sensitive: cleared once handled
        self.nmi_armed = False   # NMI only counts after S has been loaded
        self.waiting = 0         # 0 = active, 1 = SYNC, 2 = CWAI

    def reset(self):
        self.dp = 0
        self.cc = CC_I | CC_F
        self.waiting = 0
        self.nmi = self.nmi_armed = False
        self.pc = self.read16(0xFFFE)

    # ----- memory --------------------------------------------------------
    def read16(self, addr):
        return (self.read(addr) << 8) | self.read((addr + 1) & 0xFFFF)

    def write16(self, addr, value):
        self.write(addr, value >> 8)
        self.write((addr + 1) & 0xFFFF, value & 0xFF)

    def fetch(self):
        pc = self.pc
        self.pc = (pc + 1) & 0xFFFF
        return self.read(pc)

    def fetch16(self):
        pc = self.pc
        self.pc = (pc + 2) & 0xFFFF
        return (self.read(pc) << 8) | self.read((pc + 1) & 0xFFFF)

    # ----- stack ---------------------------------------------------------
    def push8(self, value):
        self.s = (self.s - 1) & 0xFFFF
        self.write(self.s, value)

    def push16(self, value):
        self.push8(value & 0xFF)
        self.push8(value >> 8)

    def pull8(self):
        value = self.read(self.s)
        self.s = (self.s + 1) & 0xFFFF
        return value

    def pull16(self):
        hi = self.pull8()
        return (hi << 8) | self.pull8()

    def push_all(self):
        self.push16(self.pc)
        self.push16(self.u)
        self.push16(self.y)
        self.push16(self.x)
        self.push8(self.dp)
        self.push8(self.b)
        self.push8(self.a)
        self.push8(self.cc)

    # ----- interrupts ----------------------------------------------------
    def _interrupt(self):
        """Handle a pending interrupt; returns the cycles, or 0."""
        cc = self.cc
        if self.nmi and self.nmi_armed:
            vector, mask, full = 0xFFFC, CC_I | CC_F, True
            self.nmi = False
        elif self.firq and not cc & CC_F:
            vector, mask, full = 0xFFF6, CC_I | CC_F, False
            self.firq = False        # on the Vectrex it is only a short pulse
        elif self.irq and not cc & CC_I:
            vector, mask, full = 0xFFF8, CC_I, True
        else:
            return 0
        if self.waiting == 2:            # CWAI has already stacked everything
            cycles = 7
        elif full:
            self.cc |= CC_E
            self.push_all()
            cycles = 19
        else:
            self.cc &= ~CC_E & 0xFF
            self.push16(self.pc)
            self.push8(self.cc)
            cycles = 10
        self.waiting = 0
        self.cc |= mask
        self.pc = self.read16(vector)
        return cycles

    # ----- execution -----------------------------------------------------
    def step(self):
        """Run 1 instruction or interrupt; returns the number of cycles."""
        if self.irq or self.firq or self.nmi:
            cycles = self._interrupt()
            if cycles:
                return cycles
            if self.waiting == 1:        # SYNC also ends on a masked IRQ
                self.waiting = 0
        if self.waiting:
            return 1
        pc = self.pc
        op = self.read(pc)
        self.pc = (pc + 1) & 0xFFFF
        self.cycles = CYCLES[op]
        OPS[op](self)
        return self.cycles

    def run(self, cycles):
        """Run at least `cycles` cycles; returns the actual number."""
        done = 0
        while done < cycles:
            done += self.step()
        return done


# ===== Addressing ==========================================================
def ea_direct(cpu):
    return (cpu.dp << 8) | cpu.fetch()


def ea_extended(cpu):
    return cpu.fetch16()


def ea_indexed(cpu):
    post = cpu.fetch()
    sel = (post >> 5) & 3
    if sel == 0:
        base = cpu.x
    elif sel == 1:
        base = cpu.y
    elif sel == 2:
        base = cpu.u
    else:
        base = cpu.s

    if not post & 0x80:                  # signed 5-bit offset
        cpu.cycles += 1
        off = post & 0x1F
        return (base + (off - 32 if off & 0x10 else off)) & 0xFFFF

    mode = post & 0x0F
    if mode == 4:                        # ,R
        ea = base
    elif mode <= 3:                      # auto-increment/decrement
        if mode == 0:
            ea, new, extra = base, base + 1, 2
        elif mode == 1:
            ea, new, extra = base, base + 2, 3
        elif mode == 2:
            ea = new = (base - 1) & 0xFFFF
            extra = 2
        else:
            ea = new = (base - 2) & 0xFFFF
            extra = 3
        new &= 0xFFFF
        if sel == 0:
            cpu.x = new
        elif sel == 1:
            cpu.y = new
        elif sel == 2:
            cpu.u = new
        else:
            cpu.s = new
        cpu.cycles += extra
    elif mode == 5:                      # B,R
        ea = base + (cpu.b ^ 0x80) - 0x80
        cpu.cycles += 1
    elif mode == 6:                      # A,R
        ea = base + (cpu.a ^ 0x80) - 0x80
        cpu.cycles += 1
    elif mode == 8:                      # n8,R
        ea = base + (cpu.fetch() ^ 0x80) - 0x80
        cpu.cycles += 1
    elif mode == 9:                      # n16,R
        ea = base + cpu.fetch16()
        cpu.cycles += 4
    elif mode == 11:                     # D,R
        ea = base + ((cpu.a << 8) | cpu.b)
        cpu.cycles += 4
    elif mode == 12:                     # n8,PC
        off = (cpu.fetch() ^ 0x80) - 0x80
        ea = cpu.pc + off
        cpu.cycles += 1
    elif mode == 13:                     # n16,PC
        off = cpu.fetch16()
        ea = cpu.pc + off
        cpu.cycles += 5
    elif mode == 15 and post & 0x10:     # [n16]
        ea = cpu.fetch16()
        cpu.cycles += 2                  # + 3 for indirect = 5
    else:
        raise IllegalOpcode(_("invalid index postbyte $%02X") % post)
    ea &= 0xFFFF
    if post & 0x10:                      # indirect
        ea = cpu.read16(ea)
        cpu.cycles += 3
    return ea


# ===== 8-bit arithmetic ====================================================
def add8(cpu, a, m, c):
    t = a + m + c
    r = t & 0xFF
    cc = (cpu.cc & 0xD0) | NZ8[r] | (t >> 8)
    if (a ^ m ^ t) & 0x10:
        cc |= CC_H
    if (a ^ r) & (m ^ r) & 0x80:
        cc |= CC_V
    cpu.cc = cc
    return r


def sub8(cpu, a, m, c):
    t = a - m - c
    r = t & 0xFF
    cc = (cpu.cc & 0xF0) | NZ8[r]
    if t < 0:
        cc |= CC_C
    if (a ^ m) & (a ^ r) & 0x80:
        cc |= CC_V
    cpu.cc = cc
    return r


def alu_sub(cpu, a, m): return sub8(cpu, a, m, 0)
def alu_sbc(cpu, a, m): return sub8(cpu, a, m, cpu.cc & 1)
def alu_add(cpu, a, m): return add8(cpu, a, m, 0)
def alu_adc(cpu, a, m): return add8(cpu, a, m, cpu.cc & 1)


def alu_and(cpu, a, m):
    r = a & m
    cpu.cc = (cpu.cc & 0xF1) | NZ8[r]
    return r


def alu_eor(cpu, a, m):
    r = a ^ m
    cpu.cc = (cpu.cc & 0xF1) | NZ8[r]
    return r


def alu_or(cpu, a, m):
    r = a | m
    cpu.cc = (cpu.cc & 0xF1) | NZ8[r]
    return r


def alu_ld(cpu, a, m):
    cpu.cc = (cpu.cc & 0xF1) | NZ8[m]
    return m


# ===== read-modify-write ===================================================
def rmw_neg(cpu, v):
    r = -v & 0xFF
    cpu.cc = ((cpu.cc & 0xF0) | NZ8[r] | (CC_C if v else 0)
              | (CC_V if v == 0x80 else 0))
    return r


def rmw_com(cpu, v):
    r = v ^ 0xFF
    cpu.cc = (cpu.cc & 0xF0) | NZ8[r] | CC_C
    return r


def rmw_lsr(cpu, v):
    r = v >> 1
    cpu.cc = (cpu.cc & 0xF2) | NZ8[r] | (v & 1)
    return r


def rmw_ror(cpu, v):
    r = (v >> 1) | ((cpu.cc & 1) << 7)
    cpu.cc = (cpu.cc & 0xF2) | NZ8[r] | (v & 1)
    return r


def rmw_asr(cpu, v):
    r = (v >> 1) | (v & 0x80)
    cpu.cc = (cpu.cc & 0xF2) | NZ8[r] | (v & 1)
    return r


def rmw_asl(cpu, v):
    r = (v << 1) & 0xFF
    cpu.cc = ((cpu.cc & 0xF0) | NZ8[r] | (v >> 7)
              | (CC_V if (v ^ r) & 0x80 else 0))
    return r


def rmw_rol(cpu, v):
    r = ((v << 1) & 0xFF) | (cpu.cc & 1)
    cpu.cc = ((cpu.cc & 0xF0) | NZ8[r] | (v >> 7)
              | (CC_V if (v ^ r) & 0x80 else 0))
    return r


def rmw_dec(cpu, v):
    r = (v - 1) & 0xFF
    cpu.cc = (cpu.cc & 0xF1) | NZ8[r] | (CC_V if v == 0x80 else 0)
    return r


def rmw_inc(cpu, v):
    r = (v + 1) & 0xFF
    cpu.cc = (cpu.cc & 0xF1) | NZ8[r] | (CC_V if v == 0x7F else 0)
    return r


def rmw_clr(cpu, v):
    cpu.cc = (cpu.cc & 0xF0) | CC_Z
    return 0


# ===== 16-bit arithmetic ===================================================
def nz16(v):
    return (CC_Z if v == 0 else 0) | (CC_N if v & 0x8000 else 0)


def sub16(cpu, a, m):
    t = a - m
    r = t & 0xFFFF
    cc = (cpu.cc & 0xF0) | nz16(r)
    if t < 0:
        cc |= CC_C
    if (a ^ m) & (a ^ r) & 0x8000:
        cc |= CC_V
    cpu.cc = cc
    return r


def add16(cpu, a, m):
    t = a + m
    r = t & 0xFFFF
    cc = (cpu.cc & 0xF0) | nz16(r) | (t >> 16)
    if (a ^ r) & (m ^ r) & 0x8000:
        cc |= CC_V
    cpu.cc = cc
    return r


# ===== Registers by name or number =========================================
def get_d(cpu): return (cpu.a << 8) | cpu.b
def get_x(cpu): return cpu.x
def get_y(cpu): return cpu.y
def get_u(cpu): return cpu.u
def get_s(cpu): return cpu.s


def set_d(cpu, v):
    cpu.a = v >> 8
    cpu.b = v & 0xFF


def set_x(cpu, v): cpu.x = v
def set_y(cpu, v): cpu.y = v
def set_u(cpu, v): cpu.u = v


def set_s(cpu, v):
    cpu.s = v
    cpu.nmi_armed = True


GET16 = {"d": get_d, "x": get_x, "y": get_y, "u": get_u, "s": get_s}
SET16 = {"d": set_d, "x": set_x, "y": set_y, "u": set_u, "s": set_s}


def reg_get(cpu, n):
    """Register value for TFR/EXG; 8-bit registers get $FF as high byte."""
    if n == 0: return (cpu.a << 8) | cpu.b
    if n == 1: return cpu.x
    if n == 2: return cpu.y
    if n == 3: return cpu.u
    if n == 4: return cpu.s
    if n == 5: return cpu.pc
    if n == 8: return 0xFF00 | cpu.a
    if n == 9: return 0xFF00 | cpu.b
    if n == 10: return 0xFF00 | cpu.cc
    if n == 11: return 0xFF00 | cpu.dp
    raise IllegalOpcode(_("invalid register %d in TFR/EXG") % n)


def reg_set(cpu, n, v):
    if n == 0: set_d(cpu, v)
    elif n == 1: cpu.x = v
    elif n == 2: cpu.y = v
    elif n == 3: cpu.u = v
    elif n == 4: set_s(cpu, v)
    elif n == 5: cpu.pc = v
    elif n == 8: cpu.a = v & 0xFF
    elif n == 9: cpu.b = v & 0xFF
    elif n == 10: cpu.cc = v & 0xFF
    elif n == 11: cpu.dp = v & 0xFF
    else: raise IllegalOpcode(_("invalid register %d in TFR/EXG") % n)


# ===== Factories for opcode handlers =======================================
def make_alu(fn, reg, ea, store=True):
    """fn(cpu, reg, memory) -> reg; ea None = immediate."""
    if reg == "a":
        if ea is None:
            def h(cpu):
                r = fn(cpu, cpu.a, cpu.fetch())
                if store: cpu.a = r
        else:
            def h(cpu):
                r = fn(cpu, cpu.a, cpu.read(ea(cpu)))
                if store: cpu.a = r
    else:
        if ea is None:
            def h(cpu):
                r = fn(cpu, cpu.b, cpu.fetch())
                if store: cpu.b = r
        else:
            def h(cpu):
                r = fn(cpu, cpu.b, cpu.read(ea(cpu)))
                if store: cpu.b = r
    return h


def make_st8(reg, ea):
    if reg == "a":
        def h(cpu):
            addr = ea(cpu)
            cpu.cc = (cpu.cc & 0xF1) | NZ8[cpu.a]
            cpu.write(addr, cpu.a)
    else:
        def h(cpu):
            addr = ea(cpu)
            cpu.cc = (cpu.cc & 0xF1) | NZ8[cpu.b]
            cpu.write(addr, cpu.b)
    return h


def make_ld16(reg, ea):
    setter = SET16[reg]

    def h(cpu):
        v = cpu.fetch16() if ea is None else cpu.read16(ea(cpu))
        cpu.cc = (cpu.cc & 0xF1) | nz16(v)
        setter(cpu, v)
    return h


def make_st16(reg, ea):
    getter = GET16[reg]

    def h(cpu):
        addr = ea(cpu)
        v = getter(cpu)
        cpu.cc = (cpu.cc & 0xF1) | nz16(v)
        cpu.write16(addr, v)
    return h


def make_math16(fn, reg, ea, store):
    getter, setter = GET16[reg], SET16[reg]

    def h(cpu):
        m = cpu.fetch16() if ea is None else cpu.read16(ea(cpu))
        r = fn(cpu, getter(cpu), m)
        if store:
            setter(cpu, r)
    return h


def make_rmw_mem(fn, ea):
    def h(cpu):
        addr = ea(cpu)
        cpu.write(addr, fn(cpu, cpu.read(addr)))
    return h


def make_rmw_a(fn):
    def h(cpu): cpu.a = fn(cpu, cpu.a)
    return h


def make_rmw_b(fn):
    def h(cpu): cpu.b = fn(cpu, cpu.b)
    return h


def make_tst(ea):
    def h(cpu):
        cpu.cc = (cpu.cc & 0xF1) | NZ8[cpu.read(ea(cpu))]
    return h


def make_jmp(ea):
    def h(cpu): cpu.pc = ea(cpu)
    return h


def make_jsr(ea):
    def h(cpu):
        addr = ea(cpu)
        cpu.push16(cpu.pc)
        cpu.pc = addr
    return h


def condition(n, cc):
    """Is condition n (low nibble of the branch opcode) met?"""
    base = n >> 1
    if base == 0: r = True                                   # BRA
    elif base == 1: r = not cc & (CC_C | CC_Z)               # BHI
    elif base == 2: r = not cc & CC_C                        # BCC
    elif base == 3: r = not cc & CC_Z                        # BNE
    elif base == 4: r = not cc & CC_V                        # BVC
    elif base == 5: r = not cc & CC_N                        # BPL
    elif base == 6: r = ((cc >> 3) ^ (cc >> 1)) & 1 == 0     # BGE
    else: r = ((cc >> 3) ^ (cc >> 1)) & 1 == 0 and not cc & CC_Z  # BGT
    return r != bool(n & 1)


# All 16 conditions x 256 possible CC values, precomputed
COND = [[condition(n, cc) for cc in range(256)] for n in range(16)]


def make_branch(n):
    table = COND[n]

    def h(cpu):
        off = cpu.fetch()
        if table[cpu.cc]:
            cpu.pc = (cpu.pc + (off ^ 0x80) - 0x80) & 0xFFFF
    return h


def make_lbranch(n):
    table = COND[n]

    def h(cpu):
        off = cpu.fetch16()
        if table[cpu.cc]:
            cpu.pc = (cpu.pc + off) & 0xFFFF
            cpu.cycles += 1
    return h


def make_push(use_s):
    def h(cpu):
        post = cpu.fetch()
        sp = cpu.s if use_s else cpu.u
        start = sp
        if post & 0x80:
            sp = _push16(cpu, sp, cpu.pc)
        if post & 0x40:
            sp = _push16(cpu, sp, cpu.u if use_s else cpu.s)
        if post & 0x20:
            sp = _push16(cpu, sp, cpu.y)
        if post & 0x10:
            sp = _push16(cpu, sp, cpu.x)
        if post & 0x08:
            sp = (sp - 1) & 0xFFFF
            cpu.write(sp, cpu.dp)
        if post & 0x04:
            sp = (sp - 1) & 0xFFFF
            cpu.write(sp, cpu.b)
        if post & 0x02:
            sp = (sp - 1) & 0xFFFF
            cpu.write(sp, cpu.a)
        if post & 0x01:
            sp = (sp - 1) & 0xFFFF
            cpu.write(sp, cpu.cc)
        if use_s:
            cpu.s = sp
        else:
            cpu.u = sp
        cpu.cycles += (start - sp) & 0xFFFF     # 1 cycle per byte
    return h


def _push16(cpu, sp, v):
    sp = (sp - 2) & 0xFFFF
    cpu.write((sp + 1) & 0xFFFF, v & 0xFF)
    cpu.write(sp, v >> 8)
    return sp


def make_pull(use_s):
    def h(cpu):
        post = cpu.fetch()
        sp = cpu.s if use_s else cpu.u
        start = sp
        other = -1
        if post & 0x01:
            cpu.cc = cpu.read(sp)
            sp = (sp + 1) & 0xFFFF
        if post & 0x02:
            cpu.a = cpu.read(sp)
            sp = (sp + 1) & 0xFFFF
        if post & 0x04:
            cpu.b = cpu.read(sp)
            sp = (sp + 1) & 0xFFFF
        if post & 0x08:
            cpu.dp = cpu.read(sp)
            sp = (sp + 1) & 0xFFFF
        if post & 0x10:
            cpu.x = cpu.read16(sp)
            sp = (sp + 2) & 0xFFFF
        if post & 0x20:
            cpu.y = cpu.read16(sp)
            sp = (sp + 2) & 0xFFFF
        if post & 0x40:
            other = cpu.read16(sp)
            sp = (sp + 2) & 0xFFFF
        if post & 0x80:
            cpu.pc = cpu.read16(sp)
            sp = (sp + 2) & 0xFFFF
        if use_s:
            cpu.s = sp
            if other >= 0:
                cpu.u = other
        else:
            cpu.u = sp
            if other >= 0:
                set_s(cpu, other)
        cpu.cycles += (sp - start) & 0xFFFF
    return h


def make_swi(vector, mask):
    def h(cpu):
        cpu.cc |= CC_E
        cpu.push_all()
        cpu.cc |= mask
        cpu.pc = cpu.read16(vector)
    return h


# ===== Individual instructions =============================================
def op_illegal(cpu):
    addr = (cpu.pc - 1) & 0xFFFF
    raise IllegalOpcode(_("illegal opcode $%02X at $%04X")
                        % (cpu.read(addr), addr))


def op_nop(cpu):
    pass


def op_sync(cpu):
    cpu.waiting = 1


def op_cwai(cpu):
    cpu.cc = (cpu.cc & cpu.fetch()) | CC_E
    cpu.push_all()
    cpu.waiting = 2


def op_lbra(cpu):
    off = cpu.fetch16()
    cpu.pc = (cpu.pc + off) & 0xFFFF


def op_lbsr(cpu):
    off = cpu.fetch16()
    cpu.push16(cpu.pc)
    cpu.pc = (cpu.pc + off) & 0xFFFF


def op_bsr(cpu):
    off = (cpu.fetch() ^ 0x80) - 0x80
    cpu.push16(cpu.pc)
    cpu.pc = (cpu.pc + off) & 0xFFFF


def op_daa(cpu):
    a, cc = cpu.a, cpu.cc
    corr = 0
    if a & 0x0F > 9 or cc & CC_H:
        corr = 0x06
    if a > 0x99 or cc & CC_C:
        corr |= 0x60
    t = a + corr
    cpu.a = t & 0xFF
    # C stays set if it was set; V is cleared (officially undefined)
    cpu.cc = (cc & 0xF1) | NZ8[cpu.a] | (t >> 8)


def op_orcc(cpu):
    cpu.cc |= cpu.fetch()


def op_andcc(cpu):
    cpu.cc &= cpu.fetch()


def op_sex(cpu):
    cpu.a = 0xFF if cpu.b & 0x80 else 0
    cpu.cc = (cpu.cc & 0xF3) | nz16((cpu.a << 8) | cpu.b)


def op_exg(cpu):
    post = cpu.fetch()
    r1, r2 = post >> 4, post & 15
    v1, v2 = reg_get(cpu, r1), reg_get(cpu, r2)
    reg_set(cpu, r1, v2)
    reg_set(cpu, r2, v1)


def op_tfr(cpu):
    post = cpu.fetch()
    reg_set(cpu, post & 15, reg_get(cpu, post >> 4))


def op_leax(cpu):
    cpu.x = ea_indexed(cpu)
    cpu.cc = (cpu.cc & 0xFB) | (0 if cpu.x else CC_Z)


def op_leay(cpu):
    cpu.y = ea_indexed(cpu)
    cpu.cc = (cpu.cc & 0xFB) | (0 if cpu.y else CC_Z)


def op_leas(cpu):
    set_s(cpu, ea_indexed(cpu))


def op_leau(cpu):
    cpu.u = ea_indexed(cpu)


def op_rts(cpu):
    cpu.pc = cpu.pull16()


def op_abx(cpu):
    cpu.x = (cpu.x + cpu.b) & 0xFFFF


def op_rti(cpu):
    cpu.cc = cpu.pull8()
    if cpu.cc & CC_E:
        cpu.a = cpu.pull8()
        cpu.b = cpu.pull8()
        cpu.dp = cpu.pull8()
        cpu.x = cpu.pull16()
        cpu.y = cpu.pull16()
        cpu.u = cpu.pull16()
        cpu.cycles += 9
    cpu.pc = cpu.pull16()


def op_mul(cpu):
    r = cpu.a * cpu.b
    cpu.a = r >> 8
    cpu.b = r & 0xFF
    cpu.cc = (cpu.cc & 0xFA) | (0 if r else CC_Z) | ((r >> 7) & 1)


# ===== Undocumented instructions ===========================================
# Behaviour according to https://github.com/hoglet67/6809Decoder/wiki
def rmw_xnc(cpu, v):
    """NEG if carry is clear, COM if it is set."""
    return rmw_com(cpu, v) if cpu.cc & CC_C else rmw_neg(cpu, v)


def rmw_xdec(cpu, v):
    r = rmw_dec(cpu, v)
    cpu.cc = (cpu.cc & 0xFE) | (1 if v else 0)
    return r


def rmw_xclr(cpu, v):
    """CLR that leaves carry alone."""
    cpu.cc = (cpu.cc & 0xF1) | CC_Z
    return 0


def op_x18(cpu):
    """Scrambles the flags; the next byte is used, but not skipped."""
    m, cc = cpu.read(cpu.pc), cpu.cc
    new = ((cc & CC_F) << 1 & (m & 0x40) << 1 | (cc & CC_H) << 1 & (m & 0x20) << 1
           | (cc & CC_I) << 1 & (m & 0x10) << 1 | (cc & CC_N) << 1 & (m & 0x08) << 1
           | (cc & CC_Z) << 1 & (m & 0x04) << 1 | (cc & CC_V) << 1 & (m & 0x02) << 1
           | (cc & CC_C) << 1 & (m & 0x01) << 1 | (cc & CC_Z) >> 1 & (m & 0x04) >> 1)
    cpu.cc = new & 0xFE


def op_xres(cpu):
    """Like SWI, but through the reset vector and with the flags untouched."""
    cpu.push_all()
    cpu.pc = cpu.read16(0xFFFE)


def op_xst8(cpu):
    """STA or STB immediate: skips its operand and stores nothing."""
    cpu.fetch()
    cpu.cc = (cpu.cc & 0xF1) | CC_N


def make_xst16(reg):
    getter = GET16[reg]

    def h(cpu):
        cpu.fetch()
        cpu.write(cpu.pc, getter(cpu) & 0xFF)
        cpu.fetch()
        cpu.cc = (cpu.cc & 0xF1) | CC_N
    return h


# ===== Opcode tables =======================================================
OPS = [op_illegal] * 256
OPS10 = [op_illegal] * 256       # prefix $10
OPS11 = [op_illegal] * 256       # prefix $11

# Base cycles; indexed modes and taken long branches add their own.
# Instructions with a prefix take 1 cycle more than on page 0.
CYCLES = [
    # 0  1  2  3  4  5  6  7  8  9  A  B  C  D  E  F
    6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 3, 6,   # 0
    0, 0, 2, 4, 2, 2, 5, 9, 3, 2, 3, 2, 3, 2, 8, 6,   # 1
    3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3,   # 2
    4, 4, 4, 4, 5, 5, 5, 5, 4, 5, 3, 6, 20, 11, 19, 19,  # 3
    2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2,   # 4
    2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2,   # 5
    6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 3, 6,   # 6
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 4, 7,   # 7
    2, 2, 2, 4, 2, 2, 2, 2, 2, 2, 2, 2, 4, 7, 3, 3,   # 8
    4, 4, 4, 6, 4, 4, 4, 4, 4, 4, 4, 4, 6, 7, 5, 5,   # 9
    4, 4, 4, 6, 4, 4, 4, 4, 4, 4, 4, 4, 6, 7, 5, 5,   # A
    5, 5, 5, 7, 5, 5, 5, 5, 5, 5, 5, 5, 7, 8, 6, 6,   # B
    2, 2, 2, 4, 2, 2, 2, 2, 2, 2, 2, 2, 3, 2, 3, 3,   # C
    4, 4, 4, 6, 4, 4, 4, 4, 4, 4, 4, 4, 5, 5, 5, 5,   # D
    4, 4, 4, 6, 4, 4, 4, 4, 4, 4, 4, 4, 5, 5, 5, 5,   # E
    5, 5, 5, 7, 5, 5, 5, 5, 5, 5, 5, 5, 6, 6, 6, 6,   # F
]


def make_prefix(table):
    def h(cpu):
        op = cpu.fetch()
        # Long branches: 5 cycles (3 + 2), all others: page 0 + 1
        cpu.cycles = CYCLES[op] + (2 if 0x20 <= op <= 0x2F else 1)
        handler = table[op]
        if handler is op_illegal:        # a needless prefix is ignored
            handler = OPS[op]
        handler(cpu)
    return h


def _build_tables():
    rmw = {0x0: rmw_neg, 0x3: rmw_com, 0x4: rmw_lsr, 0x6: rmw_ror,
           0x7: rmw_asr, 0x8: rmw_asl, 0x9: rmw_rol, 0xA: rmw_dec,
           0xC: rmw_inc, 0xF: rmw_clr}
    for low, fn in rmw.items():
        OPS[0x40 | low] = make_rmw_a(fn)
        OPS[0x50 | low] = make_rmw_b(fn)
    for high, ea in ((0x00, ea_direct), (0x60, ea_indexed), (0x70, ea_extended)):
        for low, fn in rmw.items():
            OPS[high | low] = make_rmw_mem(fn, ea)
        OPS[high | 0xD] = make_tst(ea)
        OPS[high | 0xE] = make_jmp(ea)

    def tsta(cpu): cpu.cc = (cpu.cc & 0xF1) | NZ8[cpu.a]
    def tstb(cpu): cpu.cc = (cpu.cc & 0xF1) | NZ8[cpu.b]
    OPS[0x4D], OPS[0x5D] = tsta, tstb

    OPS[0x10], OPS[0x11] = make_prefix(OPS10), make_prefix(OPS11)
    for op, fn in {
        0x12: op_nop, 0x13: op_sync, 0x16: op_lbra, 0x17: op_lbsr,
        0x19: op_daa, 0x1A: op_orcc, 0x1C: op_andcc, 0x1D: op_sex,
        0x1E: op_exg, 0x1F: op_tfr, 0x30: op_leax, 0x31: op_leay,
        0x32: op_leas, 0x33: op_leau, 0x34: make_push(True),
        0x35: make_pull(True), 0x36: make_push(False), 0x37: make_pull(False),
        0x39: op_rts, 0x3A: op_abx, 0x3B: op_rti, 0x3C: op_cwai,
        0x3D: op_mul, 0x3F: make_swi(0xFFFA, CC_I | CC_F), 0x8D: op_bsr,
    }.items():
        OPS[op] = fn
    OPS10[0x3F] = make_swi(0xFFF4, 0)
    OPS11[0x3F] = make_swi(0xFFF2, 0)

    for n in range(16):
        OPS[0x20 | n] = make_branch(n)
        if n:
            OPS10[0x20 | n] = make_lbranch(n)

    alu = {0x0: (alu_sub, True), 0x1: (alu_sub, False), 0x2: (alu_sbc, True),
           0x4: (alu_and, True), 0x5: (alu_and, False), 0x6: (alu_ld, True),
           0x8: (alu_eor, True), 0x9: (alu_adc, True), 0xA: (alu_or, True),
           0xB: (alu_add, True)}
    for i, ea in enumerate((None, ea_direct, ea_indexed, ea_extended)):
        lo, hi = 0x80 | i << 4, 0xC0 | i << 4
        for low, (fn, store) in alu.items():
            OPS[lo | low] = make_alu(fn, "a", ea, store)
            OPS[hi | low] = make_alu(fn, "b", ea, store)
        OPS[lo | 0x3] = make_math16(sub16, "d", ea, True)      # SUBD
        OPS[hi | 0x3] = make_math16(add16, "d", ea, True)      # ADDD
        OPS[lo | 0xC] = make_math16(sub16, "x", ea, False)     # CMPX
        OPS10[lo | 0x3] = make_math16(sub16, "d", ea, False)   # CMPD
        OPS10[lo | 0xC] = make_math16(sub16, "y", ea, False)   # CMPY
        OPS11[lo | 0x3] = make_math16(sub16, "u", ea, False)   # CMPU
        OPS11[lo | 0xC] = make_math16(sub16, "s", ea, False)   # CMPS
        OPS[lo | 0xE] = make_ld16("x", ea)
        OPS10[lo | 0xE] = make_ld16("y", ea)
        OPS[hi | 0xC] = make_ld16("d", ea)
        OPS[hi | 0xE] = make_ld16("u", ea)
        OPS10[hi | 0xE] = make_ld16("s", ea)
        if ea is not None:
            OPS[lo | 0x7] = make_st8("a", ea)
            OPS[hi | 0x7] = make_st8("b", ea)
            OPS[lo | 0xD] = make_jsr(ea)
            OPS[lo | 0xF] = make_st16("x", ea)
            OPS10[lo | 0xF] = make_st16("y", ea)
            OPS[hi | 0xD] = make_st16("d", ea)
            OPS[hi | 0xF] = make_st16("u", ea)
            OPS10[hi | 0xF] = make_st16("s", ea)


def _add_undocumented():
    """Fill the gaps on page 0; returns the opcodes that were added."""
    before = {op for op in range(256) if OPS[op] is not op_illegal}
    extra = {0x1: rmw_neg, 0x2: rmw_xnc, 0x5: rmw_lsr, 0xB: rmw_xdec}
    for low, fn in extra.items():
        OPS[0x40 | low], OPS[0x50 | low] = make_rmw_a(fn), make_rmw_b(fn)
        for high, ea in ((0x00, ea_direct), (0x60, ea_indexed),
                         (0x70, ea_extended)):
            OPS[high | low] = make_rmw_mem(fn, ea)
    OPS[0x4E], OPS[0x5E] = make_rmw_a(rmw_xclr), make_rmw_b(rmw_xclr)
    OPS[0x18], OPS[0x1B], OPS[0x38], OPS[0x3E] = op_x18, op_nop, op_andcc, op_xres
    OPS[0x87] = OPS[0xC7] = op_xst8
    OPS[0x8F], OPS[0xCF] = make_xst16("x"), make_xst16("u")
    return {op for op in range(256) if OPS[op] is not op_illegal} - before


_build_tables()
UNDOCUMENTED = _add_undocumented()       # only $14, $15 and $CD remain illegal
