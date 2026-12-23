# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Speed of the 6809 core compared to a real Vectrex (1.5 MHz).

Run with:  python3 tools/bench_cpu6809.py   and   pypy3 tools/bench_cpu6809.py
"""
import pathlib
import platform
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from pyvecx.cpu6809 import CPU6809

CLOCK = 1500000

# Copy loop with arithmetic, stack use and a subroutine
PROGRAM = bytes.fromhex(
    "10CE8000"      # 1000        LDS  #$8000
    "8E2000"        # 1004 start  LDX  #$2000
    "108E3000"      # 1007        LDY  #$3000
    "C640"          # 100B        LDB  #$40
    "A680"          # 100D loop   LDA  ,X+
    "8B07"          # 100F        ADDA #7
    "A7A0"          # 1011        STA  ,Y+
    "8D08"          # 1013        BSR  sub
    "5A"            # 1015        DECB
    "26F5"          # 1016        BNE  loop
    "7C4000"        # 1018        INC  $4000
    "20E7"          # 101B        BRA  start
    "3406"          # 101D sub    PSHS A,B
    "EC1E"          # 101F        LDD  -2,X
    "C30101"        # 1021        ADDD #$0101
    "ED1E"          # 1024        STD  -2,X
    "48"            # 1026        ASLA
    "3586"          # 1027        PULS A,B,PC
)


def main():
    mem = bytearray(65536)
    mem[0x1000:0x1000 + len(PROGRAM)] = PROGRAM
    mem[0xFFFE:0x10000] = b"\x10\x00"

    # Ordinary functions, like the memory map of the Vectrex
    def read(addr):
        return mem[addr]

    def write(addr, value):
        mem[addr] = value

    cpu = CPU6809(read, write)
    cpu.reset()
    cpu.run(CLOCK * 2)                    # warm up (PyPy's JIT)

    cycles = count = 0
    step = cpu.step
    start = time.perf_counter()
    while time.perf_counter() - start < 4:
        for _ in range(20000):
            cycles += step()
        count += 20000
    elapsed = time.perf_counter() - start

    print("%s %s" % (platform.python_implementation(), platform.python_version()))
    print("  instructions/s: %12.0f" % (count / elapsed))
    print("  cycles/s      : %12.0f" % (cycles / elapsed))
    print("  vs. a Vectrex : %11.2fx" % (cycles / elapsed / CLOCK))


if __name__ == "__main__":
    main()
