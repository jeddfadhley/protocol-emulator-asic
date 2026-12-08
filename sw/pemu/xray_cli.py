"""The timing X-ray on real hardware (or, with --sim, on the model).

    python3 -m pemu.xray_cli self [--clkdiv 9]     PEMU X-rays its own uart_rx:
                                                   no wiring at all (loopback)
    python3 -m pemu.xray_cli calibrate             a wire from pin 8 to pin 9
    python3 -m pemu.xray_cli ws2812                a WS2812-style LED
    python3 -m pemu.xray_cli uart --baud 115200    a UART that echoes what it gets

Add --sim to run the same command against the Python model of the chip with
a simulated device (--device names one, e.g. --device 16x-3vote or SK6812),
and --port to pick the FPGA board's serial port.

Wiring (Basys 3 / pemu.fpga image; on the Tiny Tapeout demo board use the
same chip pins):
  stimulus  PEMU pin 8 = uo_out[0] = Pmod JB1
  response  PEMU pin 9 = ui_in[1]  = Pmod JC1
  ws2812    JB1 -> the first LED's DIN (through a 3.3 V -> 5 V buffer such
            as a 74AHCT125 if the LED runs on 5 V); the first LED's DOUT ->
            JC1 through a divider (e.g. 10k / 20k) down to 3.3 V. LED 1's own
            colour takes the first 24 bits; PEMU reads what it forwards.
  uart      JB1 -> the device's RX, the device's TX -> JC1, common ground,
            3.3 V levels. The device must echo every byte it receives (for
            example a microcontroller running `while (1) putc(getc());`).
  calibrate a plain wire JB1 -> JC1: measures the in/out path delay (in
            clocks) used for the WS2812 in-to-out delay. Nothing else needs it.

Status: written and run against the model only (--sim); not yet run on the
FPGA or on silicon. Results on real parts are what this command is for.
"""

import argparse
import asyncio
import os
import sys
import time

from .hostapi import HostApi
from .model import A_CTRL

CLK_HZ = 50e6


class BoardBench(HostApi):
    """The async bench API of hostapi.py over a real board (pemu_board.Pemu).
    Waiting is real time: run(n) sleeps for n clocks at 50 MHz (the serial
    link adds milliseconds on top, which only makes the waits longer)."""

    def __init__(self, chip):
        self.chip = chip
        self.cycles = 0
        # The link may supply its own sleep (the test bridge advances the
        # model's clock instead of waiting).
        self._sleep = getattr(getattr(chip, "link", None), "sleep", time.sleep)

    async def write(self, addr, value):
        self.chip.write(addr, value)

    async def read(self, addr, pop=True):
        return self.chip.read(addr)

    async def write_burst(self, addr, words):
        for i in range(0, len(words), 32):
            self.chip.write(addr, *words[i:i + 32])

    async def read_burst(self, addr, n):
        out = []
        while len(out) < n:
            k = min(64, n - len(out))
            w = self.chip.read(addr, k)
            out += [w] if k == 1 else w
        return out

    async def run(self, n):
        self.cycles += n
        # SerialLink queues writes. A reply fences the start command so the
        # full response window elapses on the FPGA even over buffered USB.
        await self.read(A_CTRL)
        self._sleep(n / CLK_HZ)


def _board(args):
    board = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board")
    if board not in sys.path:
        sys.path.insert(0, board)
    import pemu_board
    from .fpga import SerialLink
    link = args.link or SerialLink(args.port)
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    return BoardBench(chip)


def _sim(dev=None):
    from .bench import ModelBench
    b = ModelBench()
    if dev is not None:
        b.ui(dev, 1)
    return b


def _link(args, dev_factory):
    from .more.xray import PemuLink
    if args.sim:
        dev = dev_factory()
        return PemuLink(_sim(dev)), dev
    b = _board(args)
    return PemuLink(b, offset=args.offset if args.offset is not None else 8), None


def cmd_self(args, out):
    """PEMU's own uart_rx, predicted from its code and measured; no wiring."""
    from .more import xray_study as st
    b = _sim() if args.sim else _board(args)
    div = args.clkdiv
    bit = 8 * (div + 1)
    step = 4 if args.quick else 1
    cells = st.glitch_cells(bit, 1, list(range(0, bit, step)), list(range(6, bit // 2, 2 * step)))
    res, bad, shots = asyncio.run(st.self_map(b, div, cells))
    print(f"PEMU uart_rx at CLKDIV {div} ({CLK_HZ / bit:,.0f} baud): {shots} shots, "
          f"{sum(v is not None for v in res.values())} cells of the glitch map; "
          f"{len(bad)} shots differ from the prediction from uart_rx's instruction timing",
          file=out)
    for g in bad[:5]:
        print("  differs:", g, file=out)
    return 0 if not bad else 1


def cmd_calibrate(args, out):
    from .more.xray import PemuLink
    from .more.xray_devices import Wire
    b = _sim(Wire()) if args.sim else _board(args)
    off = asyncio.run(PemuLink(b).calibrate())
    print(f"path delay: {off} clocks from replay's edge to record's tick "
          f"(pass --offset {off} to ws2812)", file=out)
    return 0


def cmd_ws2812(args, out):
    import random
    from .more.xray_devices import WS2812_CLASSES, hidden, random_ws2812
    from .more.xray_fit import classify_ws, ws_report, ws_xray
    rng = random.Random(args.seed)
    link, dev = _link(args, lambda: random_ws2812(rng, args.device if args.device in
                                                  WS2812_CLASSES else None))
    res = asyncio.run(ws_xray(link))
    if "error" in res:
        print("error:", res["error"], file=out)
        return 1
    rep = ws_report(res)
    print(f"WS2812 X-ray ({link.shots} shots, {link.clocks / CLK_HZ * 1000:.1f} ms of signal):",
          file=out)
    lo, hi = rep["threshold_ns_ci"]
    print(f"  0/1 threshold  {rep['threshold_ns']:.0f} ns (95 %: {lo:.0f}-{hi:.0f} ns): a high "
          f"pulse longer than this reads as 1", file=out)
    if rep["free"]:
        a, b = rep["ticks"]
        print(f"  oscillator     free-running, period {rep['tau_ns']:.1f} ns "
              f"({1e3 / rep['tau_ns']:.2f} MHz); the bit is sampled {rep['ns']} ticks after the "
              f"edge", file=out)
        print(f"  data out       0 = {rep['out0_ns']:.0f} ns ({a} ticks), 1 = {rep['out1_ns']:.0f} ns "
              f"({b} ticks) high", file=out)
    else:
        print(f"  oscillator     none seen: the threshold is sharp to one clock "
              f"(an edge-triggered delay)", file=out)
        print(f"  data out       0 = {rep['out0_ns']:.0f} ns, 1 = {rep['out1_ns']:.0f} ns high",
              file=out)
    print(f"  reset (latch)  after {rep['reset_us'][0]:.1f}-{rep['reset_us'][1]:.1f} us low", file=out)
    print(f"  looks like     {classify_ws(rep)}", file=out)
    if dev is not None:
        print(f"  (simulated device, hidden truth: {dev.cls}, "
              f"{ {k: round(v, 1) if isinstance(v, float) else v for k, v in hidden(dev).items()} })",
              file=out)
    return 0


def cmd_uart(args, out):
    import random
    from .more.xray_devices import UART_CLASSES, UART_OUT_OF_FAMILY, hidden, random_uart
    from .more.xray_fit import classify_uart, uart_xray
    bit = CLK_HZ / args.baud
    rng = random.Random(args.seed)
    known = set(UART_CLASSES) | set(UART_OUT_OF_FAMILY)
    link, dev = _link(args, lambda: random_uart(rng, bit, args.device if args.device in known
                                                else "any"))
    post = asyncio.run(uart_xray(link, bit, shots=args.shots, seed=args.seed))
    s = post.summary()
    cls, _, why = classify_uart(post)
    vote = "majority of 3 samples" if s["votes"] == 3 else "a single sample"
    print(f"UART X-ray at {args.baud} baud ({link.shots} shots):", file=out)
    print(f"  oversampling   {s['n']} ticks per bit (odds {s['odds_n']:.3g} : 1 over the next "
          f"best)", file=out)
    if s["n"] == 0:
        where = f"at {s['sample_point']:.0%} of the bit, to the clock (no oversampling clock seen)"
    else:
        where = (f"on tick{'s' if len(s['taps']) > 1 else ''} "
                 f"{', '.join(str(t) for t in s['taps'])} of {s['n']} (sample point "
                 f"{s['sample_point']:.0%} of the bit, averaged over the start-detect delay)")
    print(f"  decision       {vote}, {where}", file=out)
    print(f"  start bit      {'re-checked at its sample point' if s['verify'] else 'not re-checked'}"
          f" (odds {s['odds_verify']:.3g} : 1)", file=out)
    print(f"  clock error    {s['err']:+.2%} (95 %: {s['err_lo']:+.2%} to {s['err_hi']:+.2%}) "
          f"relative to PEMU's clock", file=out)
    print(f"  fit check      p = {post.ppc():.3g} (below 0.001: the device is outside the model "
          f"family)", file=out)
    print(f"  looks like     {cls}" + (f" ({'; '.join(why)})" if why else ""), file=out)
    if dev is not None:
        h = hidden(dev)
        print(f"  (simulated device, hidden truth: N={h['n']} taps={dev.taps} verify={h['verify']} "
              f"clock error {h['err']:+.2%})", file=out)
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="python3 -m pemu.xray_cli",
                                description="PEMU's timing X-ray: how is another chip built?")
    p.add_argument("--port", help="serial port of the FPGA board, e.g. COM3, /dev/ttyUSB1 "
                   "(default: auto-detect)")
    p.add_argument("--sim", action="store_true", help="run on the Python model with a simulated device")
    p.add_argument("--device", help="with --sim: the device class (e.g. 16x-3vote, SK6812)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--offset", type=int, default=None, help="path delay from `calibrate`")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("self", help="X-ray PEMU's own uart_rx (no wiring)")
    s.add_argument("--clkdiv", type=int, default=9)
    s.add_argument("--quick", action="store_true")
    s.set_defaults(func=cmd_self)
    sub.add_parser("calibrate", help="path delay, with a wire from pin 8 to pin 9").set_defaults(
        func=cmd_calibrate)
    sub.add_parser("ws2812", help="X-ray a WS2812-style LED").set_defaults(func=cmd_ws2812)
    u = sub.add_parser("uart", help="X-ray a UART that echoes")
    u.add_argument("--baud", type=int, default=115200)
    u.add_argument("--shots", type=int, default=36)
    u.set_defaults(func=cmd_uart)
    return p


def main(argv=None, link=None, out=None):
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    args.link = link
    try:
        return args.func(args, out)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
