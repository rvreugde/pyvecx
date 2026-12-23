# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""The electron beam of the Vectrex: from VIA outputs to lines.

The DAC (port A) drives the X velocity directly. Through a multiplexer
(PB0-PB2), sample-and-hold circuits keep the Y velocity, the zero reference
and the brightness. In addition:
    PB7 low   the integrators run: the beam moves
    CA2 low   the beam jumps back to the centre
    CB2 high  the beam is visible

The analog circuits respond more slowly than the beam switches on and off.
Text and games are tuned for that, so these delays really matter. The values
come from the emulator Vide, minus 2 because our beam switches 2 cycles
earlier. Measured: text drawn back and forth lines up at 9 cycles, and corners
close if the movement stops within 12 cycles.

Lines are tuples (x0, y0, x1, y1, brightness 1..127). The centre is (0, 0),
right and up are positive; the screen spans about +/-16500 in X and +/-20500
in Y. A dot is a line of length zero.
"""

LIMIT = 60000                    # far off screen: the integrators are saturated

# Delays in clock cycles
DELAY_VELOCITY = 9
DELAY_RAMP_ON = 9
DELAY_RAMP_OFF = 12
DELAY_ZERO = 3

PEN_RADIUS = 500                 # the light pen sees the beam this close by

VELOCITY, RAMP, ZERO = range(3)


class Beam:
    __slots__ = ("via", "x", "y", "vx", "vy", "y_hold", "zero_ref", "z",
                 "lines", "open_line", "delays", "time", "queue",
                 "in_vx", "in_vy", "in_ramp", "in_zero",
                 "now_vx", "now_vy", "now_ramp", "now_zero", "pen", "on_pen")

    def __init__(self, via):
        self.via = via
        self.lines = []
        self.pen = None                  # position of the light pen, or None
        self.on_pen = via.pulse_ca1      # called when the pen sees the beam
        self.delays = (DELAY_VELOCITY, DELAY_RAMP_ON, DELAY_RAMP_OFF, DELAY_ZERO)
        self.reset()

    def reset(self):
        self.x = self.y = 0              # position
        self.vx = self.vy = 0            # velocity per cycle, from the VIA
        self.y_hold = self.zero_ref = 0
        self.z = 0
        self.lines.clear()
        self.open_line = None            # [x0, y0, x1, y1, z, vx, vy]
        self.time = 0
        self.queue = []                  # (time, kind, value, value)
        self.in_vx = self.in_vy = 0      # values scheduled last
        self.in_ramp = self.in_zero = False
        self.now_vx = self.now_vy = 0    # values in effect right now
        self.now_ramp = self.now_zero = False

    def sample(self):
        """Port A or B has changed: update the held values."""
        via = self.via
        dac = (via.ora ^ 0x80) - 0x80    # signed DAC value
        if not via.orb & 1:              # multiplexer enabled
            select = via.orb & 6
            if select == 0:
                self.y_hold = dac
            elif select == 2:
                self.zero_ref = dac
            elif select == 4:
                self.z = dac if dac > 0 else 0
        self.vx = dac - self.zero_ref
        self.vy = self.y_hold - self.zero_ref

    def _plan(self, change):
        queue = self.queue
        queue.append(change)
        if len(queue) > 1 and queue[-2][0] > change[0]:
            queue.sort()

    def advance(self, cycles):
        """Move the beam; the VIA outputs were constant all that time."""
        via = self.via
        acr = via.acr
        time = self.time
        end = self.time = time + cycles

        # Schedule what has changed; it takes effect after the delay
        vx, vy = self.vx, self.vy
        if vx != self.in_vx or vy != self.in_vy:
            self.in_vx, self.in_vy = vx, vy
            self._plan((time + self.delays[0], VELOCITY, vx, vy))
        ramp = not (via.t1_pb7 if acr & 0x80 else via.orb & 0x80)
        if ramp != self.in_ramp:
            self.in_ramp = ramp
            due = time + self.delays[1 if ramp else 2]
            if ramp:                     # overtakes a stop that is still pending
                self.queue = [c for c in self.queue
                              if c[1] != RAMP or c[0] < due]
            self._plan((due, RAMP, ramp, 0))
        zero = not via.ca2
        if zero != self.in_zero:
            self.in_zero = zero
            self._plan((time + self.delays[3], ZERO, zero, 0))

        z = self.z if (via.cb2s if acr & 0x10 else via.cb2h) else 0
        queue = self.queue
        while queue and queue[0][0] < end:
            due, kind, a, b = queue.pop(0)
            if due > time:
                self._move(due - time, z)
                time = due
            if kind == VELOCITY:
                self.now_vx, self.now_vy = a, b
            elif kind == RAMP:
                self.now_ramp = a
            else:
                self.now_zero = a
        self._move(end - time, z)

    def _move(self, cycles, z):
        """Move at the current velocity; z = 0 means beam off."""
        x0, y0 = self.x, self.y
        if self.now_zero:
            vx = vy = 0
            x1 = y1 = self.x = self.y = 0
        elif self.now_ramp:
            vx, vy = self.now_vx, self.now_vy
            x1 = x0 + vx * cycles
            y1 = y0 + vy * cycles
            if not (-LIMIT < x1 < LIMIT and -LIMIT < y1 < LIMIT):
                x1 = max(-LIMIT, min(LIMIT, x1))
                y1 = max(-LIMIT, min(LIMIT, y1))
            self.x, self.y = x1, y1
        else:
            vx = vy = 0
            x1, y1 = x0, y0

        line = self.open_line
        if z:
            if self.pen is not None and self._near_pen(x0, y0, x1, y1):
                self.on_pen()
            # Same direction and brightness: extend the current line
            if (line is not None and line[5] == vx and line[6] == vy
                    and line[4] == z and line[2] == x0 and line[3] == y0):
                line[2], line[3] = x1, y1
                return
            if line is not None:
                self.lines.append(tuple(line[:5]))
            self.open_line = [x0, y0, x1, y1, z, vx, vy]
        elif line is not None:
            self.lines.append(tuple(line[:5]))
            self.open_line = None

    def _near_pen(self, x0, y0, x1, y1):
        """Does this piece of a line pass the light pen?"""
        px, py = self.pen
        dx, dy = x1 - x0, y1 - y0
        length = dx * dx + dy * dy
        t = ((px - x0) * dx + (py - y0) * dy) / length if length else 0
        t = max(0, min(1, t))
        return ((x0 + t * dx - px) ** 2 + (y0 + t * dy - py) ** 2
                < PEN_RADIUS ** 2)

    def take_lines(self):
        """Return all lines since the previous call."""
        if self.open_line is not None:
            self.lines.append(tuple(self.open_line[:5]))
            self.open_line = None
        lines, self.lines = self.lines, []
        return lines
