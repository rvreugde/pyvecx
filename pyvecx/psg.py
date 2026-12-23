# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""AY-3-8912: the sound chip of the Vectrex (needs numpy).

The emulator records every register change with its time. render() turns that
into sound, frame by frame. Internally the chip counts in ticks of 8 clock
cycles (187.5 kHz); 4 ticks make 1 sound sample, so 46875 per second.
"""
import numpy as np

CLOCK = 1500000
TICK = 8                         # clock cycles per internal tick
DECIMATE = 4                     # ticks per sample
SAMPLE_RATE = CLOCK // (TICK * DECIMATE)

DAC = 16                         # pseudo register: sound through the VIA's DAC

# Measured output levels of the 16 volume steps (logarithmic)
VOLUME = np.array([0, .0137, .0205, .0291, .0423, .0618, .0847, .1369, .1691,
                   .2647, .3527, .4499, .5704, .6873, .8482, 1.0], np.float32)


def _noise_bits():
    """The complete sequence of the 17-bit noise register."""
    size = (1 << 17) - 1
    bits = np.empty(size, np.uint8)
    reg = 1
    for i in range(size):
        bits[i] = reg & 1
        reg = (reg >> 1) | (((reg ^ (reg >> 3)) & 1) << 16)
    return bits


def _envelope(shape):
    """48 steps: the first 16 once, after that the last 32 repeat."""
    cont, attack, alternate, hold = (shape & bit for bit in (8, 4, 2, 1))
    out = []
    for step in range(48):
        cycle, pos = divmod(step, 16)
        if cycle and not cont:
            level = 0
        elif cycle and hold:
            level = 15 if bool(attack) != bool(alternate) else 0
        else:
            up = bool(attack) != bool(alternate and cycle & 1)
            level = pos if up else 15 - pos
        out.append(level)
    return np.array(out, np.uint8)


NOISE = _noise_bits()
ENVELOPES = [_envelope(shape) for shape in range(16)]


class PSG:
    def __init__(self):
        self.regs = [0] * 16
        self.dac = 0
        self.tick = 0                    # absolute time, in ticks
        self.tone_count = [0, 0, 0]
        self.tone_bit = [0, 0, 0]
        self.noise_count = self.noise_pos = 0
        self.env_count = self.env_pos = 0
        self.rest = np.empty(0, np.float32)
        self.dc = 0.0

    def write(self, reg, value):
        if reg == DAC:
            self.dac = value
            return
        self.regs[reg] = value
        if reg == 13:                    # the envelope starts over
            self.env_count = self.env_pos = 0

    def render(self, events, end):
        """Make sound up to clock cycle `end`; returns int16 samples (mono).

        events: list of (clock cycle, register, value), sorted by time.
        """
        parts = [self.rest]
        for clock, reg, value in events:
            self._synthesize(clock // TICK - self.tick, parts)
            self.write(reg, value)
        self._synthesize(end // TICK - self.tick, parts)

        data = np.concatenate(parts)
        size = len(data) // DECIMATE
        self.rest = data[size * DECIMATE:]
        level = data[:size * DECIMATE].reshape(size, DECIMATE).mean(axis=1)

        # Filter out the DC offset (about 15 Hz), like a capacitor
        dc = self.dc
        out = []
        for sample in level.tolist():
            dc += (sample - dc) * 0.002
            out.append(sample - dc)
        self.dc = dc
        return (np.clip(out, -1, 1) * 32000).astype(np.int16)

    def _synthesize(self, n, parts):
        """Append n ticks with the current registers."""
        if n <= 0:
            return
        self.tick += n
        regs = self.regs
        time = np.arange(1, n + 1)
        mixer = regs[7]

        # Noise: 1 step per 2 * period ticks
        period = 2 * ((regs[6] & 0x1F) or 1)
        count = min(self.noise_count, period - 1)
        noise = None
        if mixer & 0x38 != 0x38:
            index = self.noise_pos + (count + time) // period
            noise = NOISE[index % len(NOISE)]
        steps, self.noise_count = divmod(count + n, period)
        self.noise_pos = (self.noise_pos + steps) % len(NOISE)

        # Envelope: 1 of 16 steps per 2 * period ticks
        period = 2 * ((regs[11] | regs[12] << 8) or 1)
        count = min(self.env_count, period - 1)
        envelope = None
        if (regs[8] | regs[9] | regs[10]) & 0x10:
            index = self.env_pos + (count + time) // period
            index = np.where(index < 48, index, 16 + (index - 16) % 32)
            envelope = VOLUME[ENVELOPES[regs[13] & 15][index]]
        steps, self.env_count = divmod(count + n, period)
        self.env_pos += steps
        if self.env_pos >= 48:
            self.env_pos = 16 + (self.env_pos - 16) % 32

        total = np.full(n, self.dac / 128, np.float32)
        for ch in range(3):
            period = (regs[2 * ch] | (regs[2 * ch + 1] & 15) << 8) or 1
            count = min(self.tone_count[ch], period - 1)
            volume = regs[8 + ch]
            if volume & 0x1F:
                level = envelope if volume & 0x10 else VOLUME[volume & 15]
                gate = None
                if not mixer >> ch & 1:
                    gate = (self.tone_bit[ch] + (count + time) // period) & 1
                if not mixer >> (ch + 3) & 1:
                    gate = noise if gate is None else gate & noise
                total += level if gate is None else level * gate
            toggles, self.tone_count[ch] = divmod(count + n, period)
            self.tone_bit[ch] = (self.tone_bit[ch] + toggles) & 1
        parts.append((total / 3).astype(np.float32))
