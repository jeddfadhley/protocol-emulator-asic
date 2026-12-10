"""LED grid demo for the video: two engines, same program, different bytes.

Engine 0 sends byte A on pin 8 (LED LD8) with its beat on pin 9 (LD9).
Engine 1 sends byte B on pin 11 (LD11) with its beat on pin 10 (LD10).
Both start on the same clock, so the four LEDs read, left to right on the
board: B data, B beat, A beat, A data. The beats flash together; a data LED
can change only as a beat starts, and the byte decides whether it does.

    python3 tools/video/led_grid.py --check              # model check, fast clock
    python3 tools/video/led_grid.py --out grid.json      # writes for the board
    PYTHONPATH=sw python3 -m pemu.fpga load grid.json    # on the Basys 3

The check runs the same writes with CLKDIV 0 in the reference model and
confirms every data edge is at a whole number of slots from the first beat.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

from pemu.asm import assemble_file  # noqa: E402
from pemu.host import EngineConfig, ModelHost, config_writes, load_writes, start_writes  # noqa: E402
from pemu.model import Core  # noqa: E402

SLOT = 306                 # ticks per slot (see led_grid.pasm)
SLOW = 65535               # CLKDIV for the board: 1.311 ms ticks, 0.401 s slots at 50 MHz
ENGINES = [                # (engine, data pin, beat pin)
    (0, 8, 9),
    (1, 11, 10),
]


def writes(byte_a, byte_b, clkdiv):
    prog = assemble_file(os.path.join(HERE, "led_grid.pasm"))
    w = []
    for (eng, data, beat), byte in zip(ENGINES, (byte_a, byte_b)):
        cfg = EngineConfig(clkdiv=clkdiv, out_base=data, out_count=1, side_base=beat,
                           out_right=True, pull_thresh=8, x=byte & 0xFF)
        w += load_writes(eng, prog, 0) + config_writes(eng, prog, 0, cfg)
    return w + start_writes(0b011)


def check(byte_a, byte_b, slots=20):
    core = Core()
    core.reset()
    host = ModelHost(core)
    host.apply(writes(byte_a, byte_b, 0))
    start = None
    edges = {p: [] for p in (8, 9, 10, 11)}
    last = None
    for clk in range(SLOT * slots + 10):
        host.idle()
        uo = core.outputs()[2] << 8
        if last is not None:
            for p in edges:
                if (uo ^ last) >> p & 1:
                    edges[p].append(clk)
        last = uo
    start = edges[9][0]  # first beat rise
    ok = True
    for p in (8, 11, 9, 10):
        offs = [(c - start) for c in edges[p]]
        rises_on_grid = all(o % SLOT in ((0,) if p in (8, 11) else (0, 80)) for o in offs)
        ok &= rises_on_grid
        print(f"pin {p:2}: {len(offs)} edges, offsets mod {SLOT}: "
              f"{sorted(set(o % SLOT for o in offs))} {'OK' if rises_on_grid else 'OFF GRID'}")
    if edges[9] != edges[10]:
        print("beats differ between engines")
        ok = False
    # The data must follow the bytes, LSB first, repeated.
    for (eng, data, beat), byte in zip(ENGINES, (byte_a, byte_b)):
        level, seq = 0, []
        changes = set(c - start for c in edges[data])
        for s in range(slots):
            if s * SLOT in changes:
                level ^= 1
            seq.append(level)
        want = [(byte >> (s % 8)) & 1 for s in range(slots)]
        good = seq == want
        ok &= good
        print(f"engine {eng} byte 0x{byte:02X}: slots {''.join(map(str, seq))} {'OK' if good else 'WRONG'}")
    print("PASS" if ok else "FAIL")
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--a", type=lambda s: int(s, 0), default=0x55, help="byte A (default 0x55, as in the write-up figure)")
    ap.add_argument("--b", type=lambda s: int(s, 0), default=0x0F, help="byte B (default 0x0F, as in the write-up figure)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--clkdiv", type=int, default=SLOW)
    args = ap.parse_args(argv)
    if args.check and not check(args.a, args.b):
        return 1
    if args.out:
        with open(args.out, "w") as f:
            json.dump({"writes": writes(args.a, args.b, args.clkdiv)}, f)
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
