# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the sound chip (needs numpy)."""
import unittest

try:
    import numpy as np
    from pyvecx.psg import CLOCK, DAC, ENVELOPES, NOISE, PSG, SAMPLE_RATE
except ImportError:
    np = None


@unittest.skipIf(np is None, "numpy is missing")
class PSGTest(unittest.TestCase):
    def play(self, regs, seconds=1.0):
        chip = PSG()
        events = [(0, reg, value) for reg, value in regs.items()]
        return chip.render(events, int(seconds * CLOCK)).astype(float)

    def peak(self, samples):
        """Strongest frequency in Hz."""
        spectrum = np.abs(np.fft.rfft(samples * np.hanning(len(samples))))
        return np.argmax(spectrum) * SAMPLE_RATE / len(samples)

    def test_tone_frequency(self):
        for period in (0x0D5, 0x1AC, 0x050):
            out = self.play({0: period & 255, 1: period >> 8, 7: 0x3E, 8: 15})
            self.assertAlmostEqual(self.peak(out), CLOCK / 16 / period, delta=1.5)

    def test_silence(self):
        self.assertEqual(np.abs(self.play({0: 100, 7: 0x3F})).max(), 0)

    def test_noise(self):
        self.assertEqual(len(NOISE), 131071)
        self.assertEqual(int(NOISE.sum()), 65536)    # maximal sequence
        self.assertGreater(self.play({6: 5, 7: 0x37, 8: 15}).std(), 1000)

    def test_envelope_shapes(self):
        down, up = list(range(15, -1, -1)), list(range(16))
        for shape, expected in ((0, down + [0] * 32), (4, up + [0] * 32),
                                (8, down * 3), (9, down + [0] * 32),
                                (10, down + up + down), (11, down + [15] * 32),
                                (12, up * 3), (13, up + [15] * 32),
                                (14, up + down + up), (15, up + [0] * 32)):
            self.assertEqual(ENVELOPES[shape].tolist(), expected, shape)

    def test_envelope_frequency(self):
        out = self.play({7: 0x3F, 8: 0x10, 11: 20, 13: 8})
        self.assertAlmostEqual(self.peak(out), CLOCK / 256 / 20, delta=1.5)

    def test_pieces_equal_one_render(self):
        """Rendering frame by frame gives the same as all at once."""
        regs = {0: 77, 2: 200, 6: 9, 7: 0x2C, 8: 15, 9: 16, 11: 50, 13: 14}
        events = [(i * 1001, r, v) for i, (r, v) in enumerate(regs.items())]
        whole = PSG().render(events, 300000)
        chip, parts = PSG(), []
        for end in list(range(7003, 300000, 7003)) + [300000]:
            now = [e for e in events if end - 7003 <= e[0] < end]
            parts.append(chip.render(now, end))
        parts = np.concatenate(parts)
        self.assertEqual(len(parts), len(whole))
        self.assertLessEqual(np.abs(parts.astype(int) - whole).max(), 1)

    def test_dac(self):
        chip = PSG()
        events = [(i * 1500, DAC, 100 if i & 1 else -100) for i in range(1000)]
        self.assertAlmostEqual(self.peak(chip.render(events, CLOCK)), 500, delta=2)


if __name__ == "__main__":
    unittest.main()
