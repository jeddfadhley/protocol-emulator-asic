"""Reflex latency on the bench: load sw/programs/reflex.pasm and load the
host bus while a scope measures the input-to-output delay.

    python3 -m pemu.reflexbench --traffic none      # the band alone
    python3 -m pemu.reflexbench --traffic hammer    # the band must not move
    python3 -m pemu.reflexbench --traffic imem      # +1 clock outliers

Engine 0 runs the reflex program at CLKDIV 0: IN is pin 11 (ui_in[3],
Basys 3 Pmod JC3), OUT is pin 9 (uo_out[1], Pmod JB2). OUT goes high
exactly 3 clocks after the rising edge that first samples IN low
(formal/lat_reflex.v), so on a scope triggered on IN's falling edge, OUT's
rising edge lies in a band one clock wide: 60-80 ns at 50 MHz, plus the
I/O delays. Engine 1 runs a loop that toggles pin 10 (Pmod JB3) and
sets a flag, so another engine is busy throughout.

Traffic (docs/reflex-bench.md):
  none    nothing after the setup.
  hammer  everything the theorem allows, as fast as the link goes: packet
          RAM write and read bursts, engine 0's own TX FIFO port, X, Y,
          STATUS and TIME, flags, pin 14, PIN_IN, and writes to engine 1's
          instruction memory (IMEM_SEL = engine 1 only, unused words).
  imem    hammer plus writes to engine 0's own instruction memory (unused
          words 32-47 of page 0): each write that lands in the two clocks
          after the sampling edge moves that one edge by exactly one clock.
"""

import argparse
import os
import random
import sys
import time

from .asm import assemble, assemble_file
from .host import EngineConfig, config_writes, load_writes, start_writes

PROGRAMS = os.path.join(os.path.dirname(__file__), "..", "programs")
IN_PIN, OUT_PIN, BUSY_PIN, SPARE_PIN = 11, 9, 10, 14

A_CTRL, A_FLAG_SET, A_FLAG_CLR, A_PIN_IN = 0x60, 0x6C, 0x6D, 0x62
A_ID, A_PIN_SET, A_PIN_CLR = 0x65, 0x66, 0x67
A_RAM_ADDR, A_RAM_DATA, A_IMEM_SEL, A_IMEM_PAGE = 0x68, 0x69, 0x70, 0x71
E0 = 0x40
R_X, R_Y, R_STATUS, R_TIME, R_FIFO = 0x9, 0xA, 0xD, 0xE, 0xF

BUSY = """
.program busy
loop:
    set pins, 1 [3]
    set flag, 1
    set pins, 0 [2]
    jmp loop
"""
BUSY_ORIGIN = 16
UNUSED = 0x20   # words 32-47 of page 0: no program lives there


def setup_writes(clkdiv=0):
    """The register writes that start the bench: engine 0 the reflex
    program, engine 1 the busy loop, both restarted on one clock; then
    IMEM_SEL = engine 1 only, so later program writes cannot reach engine 0."""
    reflex = assemble_file(os.path.join(PROGRAMS, "reflex.pasm"))
    busy = assemble(BUSY)
    w = [(A_CTRL, 0)]
    w += load_writes(0, reflex, 0)
    w += config_writes(0, reflex, 0, EngineConfig(clkdiv=clkdiv, set_base=OUT_PIN,
                                                  set_count=1, in_base=IN_PIN))
    w += load_writes(1, busy, BUSY_ORIGIN)
    w += config_writes(1, busy, BUSY_ORIGIN, EngineConfig(set_base=BUSY_PIN, set_count=1))
    w += [(A_IMEM_PAGE, 0)]
    w += start_writes(3)
    w += [(A_IMEM_SEL, 2)]
    return w


def traffic_round(chip, mode, rnd):
    """One round of host traffic (about 700 words over SPI). Never writes
    engine 0's configuration, CTRL, PIN_OUT or OUT's bit."""
    words = [rnd.randrange(65536) for _ in range(256)]
    chip.write(A_RAM_ADDR, 0)
    chip.write(A_RAM_DATA, *words)                  # RAM write burst (RAM port, host first)
    chip.write(A_RAM_ADDR, 0)
    chip.read(A_RAM_DATA, 64)                       # RAM read burst (a pre-read per word)
    chip.write(E0 + R_FIFO, *words[:64])            # engine 0's own TX FIFO port
    chip.write(E0 + R_X, words[0], words[1])        # engine 0's X and Y
    chip.read(E0 + R_STATUS)
    chip.read(E0 + R_TIME)
    chip.write(E0 + R_STATUS, 0x7000)               # clear its sticky bits
    chip.write(A_FLAG_SET, words[2] & 0xFE)
    chip.write(A_FLAG_CLR, 0xFF)
    chip.write(A_PIN_SET if rnd.random() < 0.5 else A_PIN_CLR, 1 << SPARE_PIN)
    chip.read(A_PIN_IN)
    chip.write(UNUSED, *words[:16])                 # engine 1's program memory (unused words)
    if mode == "imem":
        chip.write(A_IMEM_SEL, 1)
        for _ in range(32):
            chip.write(UNUSED, *words[16:32])       # engine 0's: each write freezes it 1 clock
        chip.write(A_IMEM_SEL, 2)


def run(chip, mode="hammer", seconds=60.0, clkdiv=0, seed=1, out=sys.stdout):
    if chip.read(A_ID) != 0x5045:
        raise RuntimeError("chip not found (ID read %#06x)" % chip.read(A_ID))
    for a, v in setup_writes(clkdiv):
        chip.write(a, v)
    print(f"reflex running: IN pin {IN_PIN} (Basys 3 JC3), OUT pin {OUT_PIN} (JB2), "
          f"CLKDIV {clkdiv}; engine 1 toggles pin {BUSY_PIN} (JB3)", file=out)
    if mode == "none":
        return 0
    rnd = random.Random(seed)
    t_end = time.time() + seconds
    rounds = 0
    while time.time() < t_end:
        traffic_round(chip, mode, rnd)
        rounds += 1
        if rounds % 50 == 0:
            print(f"  {rounds} rounds of '{mode}' traffic", file=out)
    print(f"done: {rounds} rounds of '{mode}' traffic", file=out)
    return 0


def main(argv=None, link=None, out=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.reflexbench", description=__doc__.split("\n")[0])
    p.add_argument("--port", default=os.environ.get("PEMU_PORT"))
    p.add_argument("--traffic", choices=("none", "hammer", "imem"), default="hammer")
    p.add_argument("--seconds", type=float, default=60.0)
    p.add_argument("--clkdiv", type=int, default=0)
    args = p.parse_args(argv)
    if link is None:
        from .fpga import SerialLink
        link = SerialLink(args.port)
    from .fpga import pemu_board
    return run(pemu_board.Pemu(link), args.traffic, args.seconds, args.clkdiv, out=out)


if __name__ == "__main__":
    sys.exit(main())
