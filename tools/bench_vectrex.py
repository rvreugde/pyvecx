# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Speed with the real system ROM: CPU, memory, VIA and beam.

Needs rom.dat in the project folder. Run with:
    python3 tools/bench_vectrex.py   and   pypy3 tools/bench_vectrex.py
"""
import pathlib
import platform
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from pyvecx.vectrex import DEFAULT_ROM, FRAME_CYCLES, Vectrex

FRAMES = 200


def measure(vec):
    start = time.perf_counter()
    vec.run(FRAMES * FRAME_CYCLES)
    ms = (time.perf_counter() - start) * 1000 / FRAMES
    return "%6.2f ms per frame of 20 ms  (%.1fx real speed)" % (ms, 20 / ms)


def main():
    if not DEFAULT_ROM.exists():
        sys.exit("rom.dat is missing in %s" % DEFAULT_ROM.parent)
    vec = Vectrex(DEFAULT_ROM.read_bytes())
    vec.run(100 * FRAME_CYCLES)                  # start up and warm up

    print("%s %s" % (platform.python_implementation(), platform.python_version()))
    vec.via.on_segment = None
    print("  CPU + VIA          :", measure(vec))
    vec.via.on_segment = vec.beam.advance
    vec.beam.take_lines()
    print("  CPU + VIA + beam   :", measure(vec))
    print("  lines per frame    : %d" % (len(vec.beam.take_lines()) / FRAMES))


if __name__ == "__main__":
    main()
