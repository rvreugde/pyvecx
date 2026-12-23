# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sound output: a buffer between the emulator and the sound card."""
import threading

import pygame._sdl2.audio as sdl
from pygame._sdl2 import sdl2

from pyvecx.psg import SAMPLE_RATE

CHUNK = 512                      # samples each time SDL asks for sound
TARGET = 0.060                   # seconds of sound to keep in stock
MAXIMUM = 0.200                  # anything beyond this is dropped


class AudioOutput:
    def __init__(self, volume=0.5):
        self.volume = volume
        self.muted = False
        self.underruns = 0
        self._buffer = bytearray()
        self._lock = threading.Lock()
        self._running = False            # only play once there is stock
        self._last = 0
        sdl2.init_subsystem(sdl2.INIT_AUDIO)
        self._device = sdl.AudioDevice(
            devicename=None, iscapture=False,         # None = default device
            frequency=SAMPLE_RATE, audioformat=sdl.AUDIO_S16, numchannels=1,
            chunksize=CHUNK, allowed_changes=0, callback=self._fill)
        self._device.pause(0)

    def _fill(self, device, stream):
        """Runs in SDL's audio thread."""
        size = len(stream)
        with self._lock:
            if self._running and len(self._buffer) < size:
                self._running = False
                self.underruns += 1
            if self._running:
                stream[:] = bytes(self._buffer[:size])
                del self._buffer[:size]
                self._last = int.from_bytes(stream[-2:], "little", signed=True)
                return
        # Nothing left: fade out, which avoids a click
        out = bytearray(size)
        count = size // 2
        for i in range(count if self._last else 0):
            value = int(self._last * (count - i) / count)
            out[2 * i:2 * i + 2] = value.to_bytes(2, "little", signed=True)
        self._last = 0
        stream[:] = bytes(out)

    def add(self, samples):
        """Add int16 samples; returns the stock in seconds."""
        gain = 0 if self.muted else self.volume
        data = (samples * gain).astype("<i2").tobytes()
        with self._lock:
            self._buffer += data
            limit = int(MAXIMUM * SAMPLE_RATE) * 2
            if len(self._buffer) > limit:
                del self._buffer[:-int(TARGET * SAMPLE_RATE) * 2]
            stock = len(self._buffer) / 2 / SAMPLE_RATE
            if stock >= TARGET:
                self._running = True
        return stock

    def pause(self):
        """Stop without counting it as an underrun."""
        with self._lock:
            self._running = False
            self._buffer.clear()

    def close(self):
        self._device.close()
