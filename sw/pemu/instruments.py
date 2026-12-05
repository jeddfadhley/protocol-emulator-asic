"""The new instruments on the Basys 3: the board side of

    python3 -m pemu.fpga bert       bit-error-rate tester (pemu.more.bert)
    python3 -m pemu.fpga wire       "What is this wire?" (pemu.autodetect)
    python3 -m pemu.fpga demo-all   the first hour with the board

Everything here talks to the chip through `xray_cli.BoardBench`, the async
bench API over a link with transfer()/reset(), so the same code runs on the
real board and, in sw/tests/test_instruments.py, on the Python model behind
a fake serial port.

The serial link is slow: every read is a USB round trip of up to 16 ms.
Two things follow:

- The BERT's poller unwraps the checker's 16-bit TIME counter with the
  host's own clock (`ClockPoller`), so a slow poll can never make it miss
  a wrap. The tick must stay long enough that the host clock pins down the
  wrap count: CLKDIV 31 (142 kbit/s) gives a TIME period of 42 ms, and the
  host only needs to know within +-21 ms when each read happened (it is
  off by about one USB frame, 1 ms).
- The recorder of `wire` runs on its own and the host only reads the packet
  RAM afterwards, so recording speed does not depend on the link at all.
"""

import asyncio
import math
import time

from . import autodetect as ad
from .asm import assemble
from .host import EngineConfig, ctrl
from .model import A_CTRL, A_PIN_SET, R_TIME
from .more import bert
from .xray_cli import BoardBench, CLK_HZ

# PEMU's input pins: by Basys 3 Pmod name (docs/fpga.md, pin map) or, on any
# board, by PEMU pin number (in9 = ui_in[1], ..., in15 = ui_in[7]).
IN_PINS = {"JC1": 9, "JC2": 10, "JC3": 11, "JC4": 15,
           "IN9": 9, "IN10": 10, "IN11": 11, "IN15": 15}
PIN_NAME = {9: "PEMU pin 9 = ui_in[1] = Pmod JC1", 10: "PEMU pin 10 = ui_in[2] = Pmod JC2",
            11: "PEMU pin 11 = ui_in[3] = Pmod JC3", 15: "PEMU pin 15 = ui_in[7] = Pmod JC4"}


def board_bench(link, cls=BoardBench):
    """Reset PEMU, check it answers, and wrap it in the async bench API."""
    import pemu_board  # sw/board, put on sys.path by pemu.fpga
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    return cls(chip)


def _clock(link):
    return getattr(link, "clock", time.monotonic)


# ======================================================================
# BERT
# ======================================================================

class ClockPoller(bert.Poller):
    """bert.Poller, but TIME wraps are counted with the host's clock, so a
    poll may take any time (bert.Poller alone needs one TIME read per
    65,536 ticks: 1.3 ms at CLKDIV 0, which a USB link cannot promise).

    Between two TIME reads the host's clock says roughly how many ticks
    passed; TIME itself gives the exact count modulo 65,536. The wrap count
    is the whole number that makes the two agree, which is exact as long as
    the host's estimate is within half a TIME period (32,768 ticks)."""

    def __init__(self, b, order, clock, tick_s):
        super().__init__(b, order)
        self.clock, self.tick_s = clock, tick_s
        self.wall = None

    async def _time(self):
        # Collect the replies of posted writes first (a USB round trip), so
        # that the TIME read below goes out as soon as the clock is read.
        drain = getattr(getattr(getattr(self.b, "chip", None), "link", None), "_drain", None)
        if drain:
            drain()
        t = self.clock()                 # the read happens just after this
        now = await self.b.read(self.eb + R_TIME, pop=False)
        if self.abs_now is None:
            self.abs_now = now
        else:
            delta = (now - self.now) & 0xFFFF
            est = (t - self.wall) / self.tick_s
            self.abs_now += delta + 65536 * max(0, round((est - delta) / 65536))
        self.now, self.wall = now, t
        return self.abs_now


def ber_upper(errors, bits, confidence=0.95):
    """Upper bound on the bit error rate (one-sided Clopper-Pearson): the
    highest BER for which seeing this few errors still has a 5 % chance.
    With no errors it is 1 - 0.05^(1/bits), about 3 / bits."""
    if bits <= 0:
        return 1.0
    alpha = 1 - confidence
    if errors == 0:
        return 1 - alpha ** (1 / bits)
    if errors >= bits:
        return 1.0

    def cdf(p):                                # P(X <= errors), X ~ Binomial(bits, p)
        lp, lq = math.log(p), math.log1p(-p)
        c = math.lgamma(bits + 1)
        return sum(math.exp(c - math.lgamma(i + 1) - math.lgamma(bits - i + 1)
                            + i * lp + (bits - i) * lq) for i in range(errors + 1))
    lo, hi = errors / bits, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if cdf(mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


async def bert_run(b, bits, order=7, clkdiv=31, external=False, clock=time.monotonic,
                   poll_bits=2000):
    clocks = (bits + 32) * bert.bit_clocks(clkdiv)
    return await bert.run_bert(
        b, clocks, order=order, clkdiv=clkdiv, loopback=not external, poll_bits=poll_bits,
        poller=lambda bb, o: ClockPoller(bb, o, clock, (clkdiv + 1) / CLK_HZ))


def _list(v, n=12):
    if not v:
        return "none"
    s = ", ".join(f"{x:,}" for x in v[:n])
    return s + (f" ... ({len(v)} in all)" if len(v) > n else "")


def bert_cmd(link, out, bits=1_000_000, order=7, clkdiv=31, external=False):
    """Run the BERT and print the result. Returns 0 when the link is clean."""
    rate = CLK_HZ / bert.bit_clocks(clkdiv)
    if clkdiv < 15:
        print(f"note: at CLKDIV {clkdiv} TIME wraps every {65.536 * (clkdiv + 1) / 50:.1f} ms; "
              "over USB the host may misjudge the wraps. On the board keep CLKDIV >= 15 "
              "(default 31).", file=out)
    if external:
        where = ("external wire: TX on Pmod JB1 (PEMU pin 8 = uo_out[0]) -> "
                 "RX on Pmod JC1 (PEMU pin 9 = ui_in[1])")
    else:
        where = "on-chip loopback (TX = RX = PEMU pin 8, nothing to wire)"
    print(f"BERT: PRBS-{order} at {rate:,.0f} bit/s (CLKDIV {clkdiv}), {where}", file=out,
          flush=True)
    b = board_bench(link)
    r = asyncio.run(bert_run(b, bits, order, clkdiv, external, _clock(link)))
    upper = ber_upper(len(r.errors), r.nbits)
    if r.nbits == 0:
        print("Nothing arrived on " + ("Pmod JC1: check the wire from JB1 to JC1."
                                         if external else "the loopback: PEMU is not working."),
              file=out)
    print(f"  bits checked      {r.nbits:,}", file=out)
    print(f"  errors            {len(r.errors):,}" +
          (f" (plus {len(r.uncertain)} uncertain, next to a resync)" if r.uncertain else ""),
          file=out)
    print(f"  error positions   {_list(r.errors)}", file=out)
    print(f"  events (resyncs)  {_list(r.events)}", file=out)
    print(f"  lost_after        {'-' if r.lost_after is None else f'{r.lost_after:,}'}"
          f"   (reports lost after this bit: too many errors between two polls)", file=out)
    print(f"  stuck_after       {'-' if r.stuck_after is None else f'{r.stuck_after:,}'}"
          f"   (the line stopped changing after this bit: wire off or dead)", file=out)
    ber = len(r.errors) / r.nbits if r.nbits else 0
    print(f"  BER               {ber:.3g} (95 % upper bound: {upper:.2g})", file=out)
    ok = (r.nbits >= bits and not r.errors and not r.uncertain and not r.events
          and r.lost_after is None and r.stuck_after is None)
    print(f"BERT {'PASSED' if ok else 'FAILED'}: {r.nbits:,} bits, {len(r.errors)} errors, "
          f"BER < {upper:.2g}", file=out)
    return 0 if ok else 1


# ======================================================================
# What is this wire?
# ======================================================================

DEMO_PIN = 9                # the generator drives uo_out[1] (Pmod JB2); in loopback the
                            # recorder's pin 9 reads it (docs/isa.md: Loopback mode)
DEMO_UART_DIV = 53          # 8 ticks per bit: 50 MHz / 432 = 115,741 baud (115200 + 0.5 %)
DEMO_PRBS_DIV = 63          # 11 ticks per bit: 50 MHz / 704 = 71 kbit/s (TIME period 84 ms)

# A UART transmitter that needs no host: it sends the byte in Y, adds one,
# and does it again ("ABCDEF..."). The line rests 12 bits between bytes, so
# the recording shows the idle level for longer than a frame (the evidence
# autodetect wants before it calls a stream UART rather than any NRZ code).
UART_COUNT = """
.program uart_count
.wrap_target
    mov osr, y              ; the next byte (low 8 bits, LSB first)
    set x, 7
    set pins, 0      [7]    ; start bit
bitloop:
    out pins, 1             ; data bit
    jmp x--, bitloop [6]
    set pins, 1      [7]    ; stop bit
    mov y, ~y        [31]   ; Y = Y + 1 (~(~Y - 1)), while the line idles
    jmp y--, next    [31]
next:
    mov y, ~y        [29]   ; stop + 12 bits of idle in all (13 x 8 ticks)
.wrap
"""

DEMOS = {"uart": "UART 8N1 at 115,741 baud sending 'ABCDEF...'",
         "prbs": "PRBS-7 at 71 kbit/s"}


class LoopbackBench(BoardBench):
    """The bench for `wire --demo`: every start keeps engine 1 (the signal
    generator) running and the chip in loopback, so the recorder and the
    decoders on engine 0 see what engine 1 drives."""

    async def start(self, mask, loopback=False):
        await self.write(A_CTRL, ctrl(enable=mask | 2, loopback=True, restart=mask & 1))

    async def flush(self):
        await self.write(A_CTRL, ctrl(enable=2, loopback=True, flush=1))


async def start_demo(b, protocol):
    """Engine 1 generates a known signal on pin 9, in loopback."""
    await b.write(A_CTRL, 0)
    if protocol == "uart":
        prog = assemble(UART_COUNT, "uart_count")
        cfg = EngineConfig(clkdiv=DEMO_UART_DIV, out_base=DEMO_PIN, set_base=DEMO_PIN,
                           set_count=1, out_right=True, y=ord("A"))
        await b.write(A_PIN_SET, 1 << DEMO_PIN)          # the line idles high
    elif protocol == "prbs":
        prog = bert.tx_program(7)
        cfg = bert.tx_cfg(7, seed=0x2B, clkdiv=DEMO_PRBS_DIV)
        cfg.out_base = DEMO_PIN
    else:
        raise ValueError(f"no demo signal {protocol!r}: choose from {', '.join(DEMOS)}")
    await b.setup(1, prog, 0, cfg)
    await b.write(A_CTRL, ctrl(enable=2, loopback=True, restart=2))


def _waiter(b, engines, seconds):
    """Wait until the recording DMA is full, or `seconds` of chip time."""
    async def wait():
        total = max(1, round(seconds * CLK_HZ))
        deadline = b.cycles + total
        step = max(2000, total // 20)
        while b.cycles < deadline:
            await b.run(min(step, deadline - b.cycles))
            left = [(await b.dma_state(e))[1] for e in engines]
            if not any(left):
                return
    return wait


async def identify(b, pins, clkdiv, seconds):
    """record -> classify -> load the decoder -> decode (as
    autodetect.what_is_this_wire, on any input pins)."""
    engines = tuple(range(len(pins)))
    recs = await ad.capture(b, _waiter(b, engines, seconds), clkdiv, pins)
    det = ad.classify2(*recs) if len(pins) == 2 else ad.classify(recs[0])
    # A signal that goes on after the recording's 128 words leaves up to 4
    # more in the RX FIFO; the decoder's DMA would take them first.
    flush = getattr(b, "flush", None)
    if flush:
        await flush()
    else:
        await b.write(A_CTRL, ctrl(flush=3))
    if det.protocol != "unknown":
        wait = _waiter(b, (0,), seconds)
        if ad.decoder_for(det) == "bert_rx":
            # bert_rx's bit count comes from one TIME read: it must come
            # within a TIME period of the start, so wait one short sleep.
            div = ad._div(det.params["bit_clocks"], 11, 0.003)
            short = min(seconds, 65536 * (div + 1) / CLK_HZ / 4)

            async def wait():
                await b.run(round(short * CLK_HZ))
        await ad.live_decode(b, det, wait, pins, clkdiv)
    return det


def _text(v):
    if isinstance(v, list) and v and all(isinstance(x, int) and 0 <= x < 256 for x in v):
        return repr(bytes(v).decode("latin-1"))
    return None


def demo_ok(protocol, det):
    """Did the demo find the signal engine 1 was sending?"""
    if protocol == "uart":
        live = (det.live or [])[1:]        # the decoder may start inside a byte
        return (det.protocol == "UART" and det.decoder == "uart_rx" and len(live) >= 8
                and all((b - a) & 0xFF == 1 for a, b in zip(live, live[1:])))
    if protocol == "prbs":
        return det.protocol == "PRBS-7" and det.decoder == "bert_rx" and det.live == [0]
    return False


def wire_cmd(link, out, pin="JC1", second_pin=None, clkdiv=0, seconds=2.0, vcd=None,
             demo=None):
    """Record, classify and decode; print the report. Returns 0 when the
    protocol was recognised (and, for a demo, it is the one sent)."""
    if demo:
        pins = (DEMO_PIN,)
        print(f"What is this wire? Demo: engine 1 sends {DEMOS.get(demo, demo)} on PEMU pin 9 "
              f"(also visible on Pmod JB2); in loopback, engine 0 records it. No wiring.",
              file=out, flush=True)
        b = board_bench(link, LoopbackBench)
        asyncio.run(start_demo(b, demo))
    else:
        pins = tuple(IN_PINS[p.upper()] for p in ([pin] + ([second_pin] if second_pin else [])))
        if len(set(pins)) != len(pins):
            raise ValueError("the two pins must differ")
        names = " and ".join(PIN_NAME[p] for p in pins)
        print(f"What is this wire? Recording {names} (GND to Pmod JC5; 3.3 V signals only), "
              f"for up to {seconds:g} s, {20 * (clkdiv + 1):g} ns per tick.", file=out,
              flush=True)
        b = board_bench(link)
    det = asyncio.run(identify(b, pins, clkdiv, seconds))
    if demo:
        asyncio.run(b.write(A_CTRL, 0))
    edges = sum(len(r) for r in det.recordings)
    if not edges:
        print("No edges recorded: is the signal connected, and is it running?", file=out)
    print(ad.report(det), file=out)
    for label, v in (("from the recording", det.data), ("live", det.live)):
        t = _text(v)
        if t and det.protocol.startswith(("UART", "DMX", "IrDA")):
            print(f"  {label} as text: {t}"[:200], file=out)
    if det.decoder and det.decoder != "host" and isinstance(det.live, list) and \
            det.protocol.startswith(("UART", "DMX", "IrDA")):
        print("  (the first live byte can be garbled: the decoder may start in the middle of "
              "one)", file=out)
    if vcd:
        ad.to_vcd(det.recordings, vcd)
        print(f"wrote {vcd} ({edges} edges): open it in PulseView or GTKWave", file=out)
    if demo:
        ok = demo_ok(demo, det)
        print(f"wire demo {'PASSED' if ok else 'FAILED'}: sent {demo}, found {det.protocol}"
              + (f", decoded live by {det.decoder}" if det.decoder else ""), file=out)
        return 0 if ok else 1
    return 0 if det.protocol != "unknown" else 1
