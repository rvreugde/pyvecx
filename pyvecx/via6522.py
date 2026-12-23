# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""MOS 6522 VIA for PyVecx.

The VIA calculates ahead per CPU instruction with advance(n) instead of per
clock cycle. Elapsed time is saved up in `pending`. Just before an output
changes (PB7, CA2, CB2 or a port), flush() passes that time to
on_segment(cycles), while the outputs still have their old value. That way the
electron beam only has work to do when something really changes.

Not emulated, because the Vectrex does not need or connect it: inputs
CB1/CB2, port latching, and shifting on an external clock (CB1).
"""

# Bits in IFR and IER
INT_CA1, INT_SR, INT_T2, INT_T1 = 0x02, 0x04, 0x20, 0x40

# Registers
ORB, ORA, DDRB, DDRA, T1CL, T1CH, T1LL, T1LH = range(8)
T2CL, T2CH, SR, ACR, PCR, IFR, IER, ORA_NH = range(8, 16)

NEVER = 1 << 30


class VIA6522:
    __slots__ = ("orb", "ora", "ddrb", "ddra", "t1c", "t1l", "t1_armed",
                 "t1_pb7", "t2c", "t2l", "t2_armed", "sr", "sr_left",
                 "sr_wait", "acr", "pcr", "ifr", "ier", "irq", "ca2", "cb2h",
                 "cb2s", "pulse", "read_a", "read_b", "write_a", "write_b",
                 "on_segment", "pending", "t2_loads",
                 "clock", "watch_pen")

    def __init__(self, read_a, read_b, write_a, write_b):
        """read_x() returns the pins of port x; write_x(v) reports a write."""
        self.read_a, self.read_b = read_a, read_b
        self.write_a, self.write_b = write_a, write_b
        self.on_segment = None
        self.pending = 0         # cycles on_segment does not know about yet
        self.clock = 0           # total time, updated by flush()
        self.watch_pen = False   # a light pen can raise CA1 while drawing
        self.t2_loads = 0        # how often timer 2 was started
        self.reset()

    def reset(self):
        self.orb = self.ora = self.ddrb = self.ddra = 0
        self.t1c = self.t1l = self.t2c = self.t2l = 0
        self.t1_armed = self.t2_armed = False    # is an IRQ still to come?
        self.t1_pb7 = 0x80
        self.sr = 0
        self.sr_left = 0         # bits left to shift
        self.sr_wait = NEVER     # cycles until the next shift
        self.acr = self.pcr = self.ifr = self.ier = 0
        self.irq = False         # IRQ line to the CPU
        self.ca2 = self.cb2h = 1
        self.cb2s = 0            # CB2 as driven by the shift register
        self.pulse = False       # CA2/CB2 must go high again after 1 cycle

    # ----- outputs -------------------------------------------------------
    @property
    def cb2(self):
        return self.cb2s if self.acr & 0x10 else self.cb2h

    @property
    def pb7(self):
        """PB7 (0 or $80): from timer 1 or from ORB."""
        return self.t1_pb7 if self.acr & 0x80 else self.orb & 0x80

    def flush(self):
        """Pass on the saved time, with the current outputs."""
        k = self.pending
        if k:
            self.pending = 0
            self.clock += k
            if self.on_segment is not None:
                self.on_segment(k)

    # ----- interrupts ----------------------------------------------------
    def _set_ifr(self, bit):
        self.ifr |= bit
        self.irq = bool(self.ifr & self.ier)

    def _clear_ifr(self, bits):
        self.ifr &= ~bits
        self.irq = bool(self.ifr & self.ier)

    # ----- registers -----------------------------------------------------
    def read(self, reg):
        if reg == IFR:
            if self.watch_pen:
                self.flush()             # did the beam just pass the pen?
            return self.ifr | (0x80 if self.irq else 0)
        if reg == ORB:
            value = (self.orb & self.ddrb) | (self.read_b() & ~self.ddrb)
            if self.acr & 0x80:
                value = (value & 0x7F) | self.t1_pb7
            return value & 0xFF
        if reg == ORA:
            self._handshake_a()
            return self.read_a()
        if reg == ORA_NH:
            return self.read_a()
        if reg == DDRB:
            return self.ddrb
        if reg == DDRA:
            return self.ddra
        if reg == T1CL:
            self._clear_ifr(INT_T1)
            return self.t1c & 0xFF
        if reg == T1CH:
            return (self.t1c >> 8) & 0xFF
        if reg == T1LL:
            return self.t1l & 0xFF
        if reg == T1LH:
            return self.t1l >> 8
        if reg == T2CL:
            self._clear_ifr(INT_T2)
            return self.t2c & 0xFF
        if reg == T2CH:
            return self.t2c >> 8
        if reg == SR:
            self._start_shift()
            return self.sr
        if reg == ACR:
            return self.acr
        if reg == PCR:
            return self.pcr
        return self.ier | 0x80

    def write(self, reg, value):
        if reg == ORB:
            self.flush()
            self.orb = value
            self.write_b(value)
            if self.pcr & 0xC0 == 0x80:          # handshake or pulse on CB2
                self.cb2h = 0
                self.pulse = self.pulse or bool(self.pcr & 0x20)
        elif reg == ORA or reg == ORA_NH:
            self.flush()
            if reg == ORA:
                self._handshake_a()
            self.ora = value
            self.write_a(value)
        elif reg == DDRB:
            self.ddrb = value
        elif reg == DDRA:
            self.ddra = value
        elif reg == T1CL or reg == T1LL:
            self.t1l = (self.t1l & 0xFF00) | value
        elif reg == T1CH:
            self.flush()
            self.t1l = self.t1c = (value << 8) | (self.t1l & 0xFF)
            self.t1_armed = True
            self.t1_pb7 = 0
            self._clear_ifr(INT_T1)
        elif reg == T1LH:
            self.t1l = (value << 8) | (self.t1l & 0xFF)
            self._clear_ifr(INT_T1)
        elif reg == T2CL:
            self.t2l = value
        elif reg == T2CH:
            self.t2c = (value << 8) | self.t2l
            self.t2_armed = True
            self.t2_loads += 1
            self._clear_ifr(INT_T2)
        elif reg == SR:
            self.sr = value
            self._start_shift()
        elif reg == ACR:
            self.flush()
            old, self.acr = self.acr, value
            if (old ^ value) & 0x1C:             # different shift mode
                self._schedule_shift()
        elif reg == PCR:
            self.flush()
            self.pcr = value
            self.ca2 = 0 if value & 0x0E == 0x0C else 1
            self.cb2h = 0 if value & 0xE0 == 0xC0 else 1
            self.pulse = False
        elif reg == IFR:
            self._clear_ifr(value & 0x7F)
        else:                                    # IER
            if value & 0x80:
                self.ier |= value & 0x7F
            else:
                self.ier &= ~value
            self.irq = bool(self.ifr & self.ier)

    def pulse_ca1(self):
        """The light pen, on input CA1, sees the beam."""
        self._set_ifr(INT_CA1)

    def _handshake_a(self):
        if self.ifr & INT_CA1:
            self._clear_ifr(INT_CA1)
        if self.pcr & 0x0C == 0x08:              # handshake or pulse on CA2
            self.flush()
            self.ca2 = 0
            self.pulse = self.pulse or bool(self.pcr & 0x02)

    # ----- shift register ------------------------------------------------
    def _shift_period(self):
        """Cycles per bit in the current mode, or NEVER."""
        mode = self.acr & 0x1C
        if mode in (0x08, 0x18):                 # system clock
            return 2
        if mode in (0x04, 0x10, 0x14):           # timer 2
            return 2 * (self.t2l + 2)
        return NEVER                             # off, or external clock

    def _start_shift(self):
        self._clear_ifr(INT_SR)
        self.sr_left = 8
        self._schedule_shift()

    def _schedule_shift(self):
        if self.sr_left or self.acr & 0x1C == 0x10:
            self.sr_wait = self._shift_period() - 1
        else:
            self.sr_wait = NEVER

    def _shift(self):
        mode = self.acr & 0x1C
        if mode & 0x10:                          # outwards, rotating
            bit = self.sr >> 7
            self.cb2s = bit
        else:                                    # inwards: CB2 supplies 0
            bit = 0
        self.sr = ((self.sr << 1) & 0xFF) | bit
        if mode == 0x10:                         # continuous, no interrupt
            self.sr_wait = self._shift_period() - 1
            return
        self.sr_left -= 1
        if self.sr_left:
            self.sr_wait = self._shift_period() - 1
        else:
            self.sr_wait = NEVER
            self._set_ifr(INT_SR)

    # ----- time ----------------------------------------------------------
    def advance(self, n):
        """Let n clock cycles pass."""
        # Timer 2 drives no output, so it can be done in one go
        if not self.acr & 0x20:                  # otherwise it counts PB6 pulses
            t2c = self.t2c - n
            if t2c < 0:
                t2c &= 0xFFFF
                if self.t2_armed:
                    self.t2_armed = False
                    self._set_ifr(INT_T2)
            self.t2c = t2c

        # Fast path: nothing changes within these n cycles
        if self.sr_wait >= n and not self.pulse:
            if self.t1c >= n:
                self.t1c -= n
                if self.sr_wait != NEVER:
                    self.sr_wait -= n
                self.pending += n
                return
            if not (self.t1_armed or self.acr & 0x40):
                self.t1c = (self.t1c - n) & 0xFFFF
                if self.sr_wait != NEVER:
                    self.sr_wait -= n
                self.pending += n
                return
        self._advance_split(n)

    def _advance_split(self, n):
        """Slow path: split at every event.

        t1c and sr_wait are the number of cycles before the cycle in which
        timer 1 underflows or a bit shifts; at 0 the moment has come.
        """
        while n:
            t1_live = self.t1_armed or self.acr & 0x40
            k = 1 if self.pulse else n
            if self.sr_wait < k:
                k = self.sr_wait
            if t1_live and self.t1c < k:
                k = self.t1c
            if k == 0:                           # cycle with event(s)
                k = 1
                self.flush()
                if self.sr_wait == 0:
                    self._shift()                # sets sr_wait again
                elif self.sr_wait != NEVER:
                    self.sr_wait -= 1
                if t1_live and self.t1c == 0:
                    self._set_ifr(INT_T1)
                    if self.acr & 0x40:          # continuous: period N + 2
                        self.t1_pb7 ^= 0x80
                        self.t1c = self.t1l + 1
                    else:
                        self.t1_pb7 = 0x80
                        self.t1_armed = False
                        self.t1c = 0xFFFF
                else:
                    self.t1c = (self.t1c - 1) & 0xFFFF
            else:
                self.t1c = (self.t1c - k) & 0xFFFF
                if self.sr_wait != NEVER:
                    self.sr_wait -= k
            self.pending += k
            if self.pulse:
                self.flush()
                self.pulse = False
                if self.pcr & 0x0E == 0x0A:
                    self.ca2 = 1
                if self.pcr & 0xE0 == 0xA0:
                    self.cb2h = 1
            n -= k
