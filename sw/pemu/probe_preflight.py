"""Wiring check before the board probe drives any XIAO pin
(docs/board-probe.md). XIAO pins stay inputs except in the last step.

1. The chip drives pins 9 (JB2) and 13 (JB8) low and high; D10 and D7
   must follow.
2. D9 -> JC2 (no pull on the Basys side): the XIAO's pull-down, then its
   pull-up, must show on the chip's PIN_IN bit 10 and on D9. A pin that
   reads 1 with the pull-down is on a supply rail: stop.
3. D8 -> JC3 (the Basys has a pull-up there): with the XIAO's pull-down,
   D8 should read 1, from the Basys pull-up through the wire. If the chip's
   PIN_IN bit 11 does not move, D8 is driven low at the weakest drive
   (2 mA) for 50 ms, and the chip must see 0.

    python3 -m pemu.probe_preflight [--xiao PORT] [--port PORT]
"""

import argparse
import os
import subprocess
import sys

from .boardprobe import open_chip, xiao_port

A_PIN_IN, A_PIN_SET, A_PIN_CLR, A_CTRL = 0x62, 0x66, 0x67, 0x60
D10, D7, D9, D8 = 3, 1, 4, 2           # RP2040 GPIOs


# GP2 low at the weakest pad drive (PADS_BANK0 GPIO2 DRIVE = 0, 2 mA),
# set before the pin becomes an output
LOW_2MA = ("from machine import Pin, mem32\np = Pin(2, Pin.IN)\n"
           "mem32[0x4001c00c] = mem32[0x4001c00c] & ~0x30\n"
           "p.init(Pin.OUT, value=0)\n")


def xiao(port, code):
    p = subprocess.run(["mpremote", "connect", port, "exec", code],
                       capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise RuntimeError(p.stdout + p.stderr)
    return p.stdout.strip()


def xread(port, pins, pull=None):
    pl = {"down": "Pin.PULL_DOWN", "up": "Pin.PULL_UP", None: "None"}[pull]
    out = xiao(port, "from machine import Pin\n"
                     f"print(''.join(str(Pin(g, Pin.IN, {pl}).value()) for g in {list(pins)}))")
    return [int(c) for c in out.splitlines()[-1]]


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m pemu.probe_preflight")
    p.add_argument("--xiao")
    p.add_argument("--port", default=os.environ.get("PEMU_PORT"))
    a = p.parse_args(argv)
    xp = xiao_port(a.xiao)
    link, chip = open_chip(a.port)
    chip.check()
    chip.write(A_CTRL, 0)
    ok = True
    try:
        # 1. chip outputs -> XIAO inputs
        for v in (0, 1, 0, 1, 0):
            chip.write(A_PIN_SET if v else A_PIN_CLR, (1 << 9) | (1 << 13))
            d10, d7 = xread(xp, (D10, D7))
            good = d10 == v and d7 == v
            ok &= good
            print(f"chip pins 9, 13 = {v}: D10 (JB2) reads {d10}, D7 (JB8) reads {d7}"
                  f" {'ok' if good else 'WRONG'}")
        # 2. D9 -> JC2
        for pull, want in (("down", 0), ("up", 1), ("down", 0)):
            x = xread(xp, (D9,), pull)[0]
            c = (chip.read(A_PIN_IN) >> 10) & 1
            good = x == want and c == want
            ok &= good
            print(f"D9 pull-{pull}: D9 reads {x}, chip pin 10 (JC2) reads {c}"
                  f" {'ok' if good else 'WRONG'}")
            if pull == "down" and x == 1:
                print("ABORT: D9 reads 1 against its pull-down: on a supply pin?")
                return 1
        # 3. D8 -> JC3
        x_dn = xread(xp, (D8,), "down")[0]
        c_dn = (chip.read(A_PIN_IN) >> 11) & 1
        x_up = xread(xp, (D8,), "up")[0]
        print(f"D8 pull-down: D8 reads {x_dn}, chip pin 11 (JC3) {c_dn}; pull-up: D8 {x_up}")
        if not ok:
            print("ABORT before driving D8: fix the wires marked WRONG")
            return 1
        xiao(xp, LOW_2MA)                 # GP2 stays low after mpremote returns
        c_lo = (chip.read(A_PIN_IN) >> 11) & 1
        xiao(xp, "from machine import Pin\nPin(2, Pin.IN)")
        c_hi = (chip.read(A_PIN_IN) >> 11) & 1
        good = c_lo == 0 and c_hi == 1
        ok &= good
        print(f"D8 driven low (2 mA): chip pin 11 reads {c_lo}; "
              f"released: {c_hi} {'ok' if good else 'WRONG'}")
    finally:
        link.close()
        try:
            xiao(xp, "from machine import Pin\n"
                     "for g in (26, 27, 28, 29, 6, 7, 0, 1, 2, 4, 3): Pin(g, Pin.IN)")
        except Exception:
            pass
    print("PREFLIGHT " + ("PASSED" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
