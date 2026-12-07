"""Hear it, then repeat it: PEMU listens to an unknown wire, works out what
it is and how it is framed, captures what it says, and says it again on
another pin (docs/replay.md).

    python3 -m pemu.repeat                       every built-in case, on the model
    python3 -m pemu.repeat uart_123456_8o2       one case
    python3 -m pemu.repeat --list
    python3 -m pemu.repeat --sigrok-cli sigrok-cli --out DIR   also judge with the real sigrok-cli

Wiring: the unknown wire on ui_in[1] (pin 9, as autodetect.py and
record/replay), the repeat on uo_out[0] (pin 8).

The steps, and where each runs:

1. Recognise (on the chip). The recogniser firmware (sw/pemu/nn/firmware.py,
   host mode: the host loads each of its seven segments into engine 0 and
   waits for it) captures windows of up to 128 pulse lengths from the pin,
   computes 83 features and runs the 83-16-7 integer network on the shared
   MAC, then votes over 5 windows. The chip answers a family (NRZ, MANCH,
   PULSE, ...) or "not sure", plus U, its estimate of one bit time. On
   "not sure" the host lets it listen again, at most ATTEMPTS times. Only
   NRZ goes on; anything else is refused.
2. Record (on the chip). record.pasm captures 127 edges into the packet RAM
   by DMA, at a tick chosen from the chip's U (about 64 ticks per bit, so a
   pause of up to about 1,000 bits fits a 16-bit interval).
3. Measure and decode (on the host). The host reads the recording and runs
   autodetect.classify(): the UART fitter finds the bit time (glitch-robust
   grid fit, refined over every edge of every passing frame), the data
   bits (5-9), parity (none/even/odd), stop bits (1 or 2) and polarity,
   and checks every frame's stop bit and parity. It must say UART with
   nothing else close; another framing that also passes is allowed only
   if it puts the same bits on the wire (same_bits); otherwise the replay
   is refused. The bytes of the frames that passed are the payload.
4. Repeat (on the chip). uart_tx_frame (TX_SOURCE below) is loaded into
   engine 0 at the CLKDIV nearest the measured rate (8 ticks per bit). The host packs each
   frame's bits (data, parity bit it computes, stop bits) into one FIFO
   word; the engine sends the start bit and times every bit.
5. Judge (host, sigrok). sigrok's own uart decoder (sw/pemu/sigrok.py runs
   it; --sigrok-cli also runs the real sigrok-cli on the same samples)
   decodes the repeat pin with the measured settings. PASS when it gives
   exactly the captured bytes with no parity or framing error, and the
   captured bytes also appear, in order, in sigrok's decode of the
   original wire over the recording.

Every step is ordinary firmware and host code; no RTL change. The same
`hear_and_repeat(b, ...)` runs on the reference model (ModelBench) and on
the chip's RTL over the SPI port (test/test_repeat_rtl.py, in lockstep
with the model every clock).
"""

import argparse
import asyncio
import json
import os
import random
import re
import sys

from . import autodetect as ad
from .asm import assemble
from . import sigrok
from .host import EngineConfig
from .model import A_PIN_SET
from .nn import firmware as F
from .nn import onchip as O

CLK_HZ = 50e6
SIG_IN = 9            # ui_in[1]: the unknown wire
TX_PIN = 8            # uo_out[0]: the repeat
K = 5                 # recogniser windows per listen (the firmware's K)
ATTEMPTS = 3          # listens until the recogniser answers
REC_TICKS_PER_BIT = 64
TX_TICKS_PER_BIT = 8  # uart_tx_frame below

# The transmitter. Kept here rather than in sw/programs/ (whose programs
# are built into the docs playground).
TX_SOURCE = """\
.program uart_tx_frame
; UART transmitter for any framing (5-9 data bits, any parity, 1 or 2 stop
; bits), LSB first, idle high. Used by "hear it, then repeat it"
; (docs/replay.md). One bit lasts 8 ticks:
;   CLKDIV = clk / (8 * baud) - 1
; Config: out_base = set_base = TX pin, set_count = 1, out_right;
;         Y = (bits after the start bit) - 1.
; Host: drive TX high (PIN_SET) before starting. Each TX FIFO word holds
; one frame's bits after the start bit, first bit in bit 0: the data bits,
; then the parity bit if any, then the stop bits (ones). The engine sends
; the start bit and times every bit; the host packs the bits.
; The last stop bit lasts 2 ticks longer (pull, mov): an idle line.
.wrap_target
    pull                    ; wait for a frame (line idles high)
    mov x, y                ; bits after the start bit - 1
    set pins, 0      [7]    ; start bit
bitloop:
    out pins, 1             ; data, parity, stop bits
    jmp x--, bitloop [6]
.wrap
"""


def tx_program():
    return assemble(TX_SOURCE)


# ======================================================================
# The unknown wires (device models on a ui pin)
# ======================================================================

class Wire:
    """Drives a ui pin from a sorted list of edge times (clocks from the
    bench's start), from level `idle`."""

    def __init__(self, idle, edges):
        self.level, self.edges, self.k, self.t = idle, edges, 0, 0

    def step(self, wires):
        while self.k < len(self.edges) and self.edges[self.k] <= self.t:
            self.level ^= 1
            self.k += 1
        self.t += 1
        return self.level


def uart_frame_bits(byte, nb, par, stop):
    """The bits after the start bit, in time order: data LSB first, parity, stop."""
    bits = [(byte >> i) & 1 for i in range(nb)]
    if par != "N":
        p = sum(bits) & 1
        bits.append(p if par == "E" else p ^ 1)
    return bits + [1] * stop


def uart_edges(stream_msgs, baud, nb, par, stop, gap_s, lead=3000, clk_hz=CLK_HZ):
    """Edges of messages sent back to back, with a pause of gap_s between messages."""
    T = clk_hz / baud
    edges, level, t = [], 1, float(lead)
    for msg in stream_msgs:
        for byte in msg:
            for b in [0] + uart_frame_bits(byte, nb, par, stop):
                if b != level:
                    edges.append(round(t))
                    level = b
                t += T
        t += gap_s * clk_hz
    return edges


def manchester_edges(rng, bit_s=100e-6, n_msgs=60, msg_bits=64, gap_s=3e-3, clk_hz=CLK_HZ):
    """IEEE Manchester bursts (idle low, a 1 is low-high), random data."""
    h = bit_s * clk_hz / 2
    edges, level, t = [], 0, 3000.0
    for _ in range(n_msgs):
        for _ in range(msg_bits):
            b = rng.getrandbits(1)
            for half in ((0, 1) if b else (1, 0)):
                if half != level:
                    edges.append(round(t))
                    level = half
                t += h
        if level:
            edges.append(round(t))
            level = 0
        t += gap_s * clk_hz
    return edges


def noise_edges(rng, n=20000, lo=40, hi=4000):
    """Random toggles: no protocol at all."""
    edges, t = [], 3000
    for _ in range(n):
        t += rng.randint(lo, hi)
        edges.append(t)
    return edges


TEXT = b"PEMU heard this wire and says it back. 0123456789 abcdefghijklmnopqrstuvwxyz!"


def _messages(rng, n_msgs=60, msg_len=16, nb=8):
    mask = (1 << nb) - 1
    return [bytes(rng.choice(TEXT) & mask for _ in range(msg_len)) for _ in range(n_msgs)]


# name: (kind, parameters). UART: (baud, data bits, parity, stop bits).
CASES = {
    "uart_31250_8n1": ("uart", (31250, 8, "N", 1)),
    "uart_57600_7e1": ("uart", (57600, 7, "E", 1)),
    "uart_123456_8o2": ("uart", (123456, 8, "O", 2)),
    "manchester": ("manchester", None),
    "noise": ("noise", None),
}


def make_case(name, seed=1):
    """(idle level, edges, truth dict) for a built-in case."""
    kind, p = CASES[name]
    rng = random.Random(f"repeat:{name}:{seed}")
    if kind == "uart":
        baud, nb, par, stop = p
        msgs = _messages(rng, nb=nb)
        return 1, uart_edges(msgs, baud, nb, par, stop, 3e-3), dict(
            kind="uart", baud=baud, data_bits=nb, parity=par, stop_bits=stop,
            stream=b"".join(msgs), expect="replay")
    if kind == "manchester":
        return 0, manchester_edges(rng), dict(kind="manchester", expect="refuse")
    return 1, noise_edges(rng), dict(kind="noise", expect="refuse")


# ======================================================================
# The recogniser, driven over the async bench API (model or RTL over SPI)
# ======================================================================

class Recogniser:
    """sw/pemu/nn/firmware.py's Host (host mode) on a bench: the same
    register writes, awaited. Engine 0 owns the MAC and runs the segments."""

    def __init__(self, b, pin=SIG_IN, clkdiv=0, poll=64):
        self.b, self.pin, self.clkdiv, self.poll = b, pin, clkdiv, poll
        self.progs = {n: F.program(n) for n in F.SEGMENTS}
        self.unit = None

    async def load_model(self, ram):
        b = self.b
        await b.ram_write(0, ram[:F.FEAT])
        await b.ram_write(F.FEAT + F.S_W, [0])
        await b.write(0x7A, 4)                       # MAC_CTRL: EN, owner engine 0

    async def phase(self, name, timeout=4_000_000):
        b, p = self.b, self.progs[name]
        en1 = (await b.read(0x60, pop=False)) & 2
        await b.write(0x60, en1)                     # engine 0 off
        await b.write(0x70, 1)                       # IMEM_SEL: engine 0
        for page in range(0, len(p.code), 64):
            await b.write(0x71, page >> 6)
            for a, w in enumerate(p.code[page:page + 64]):
                await b.write(a, w)
        await b.write(0x71, 0)
        await b.write(0x70, 3)
        for off, v in ((0, self.clkdiv), (1, p.prog_reg(0)), (6, p.trap_reg()), (2, self.pin << 12),
                       (3, self.pin << 12), (4, 0x0002), (5, F.TRAP_TIMEOUT), (8, F.FEAT), (9, 0), (10, 0)):
            await b.write(0x40 + off, v)
        await b.write(0x6D, 0x40)                    # clear flag 6
        await b.write(0x60, en1 | 1 | 1 << 4)        # restart + enable engine 0
        t0 = b.cycles
        while not (await b.read(0x61, pop=False)) & 0x40:
            await b.run(self.poll)
            if b.cycles - t0 > timeout:
                raise TimeoutError(f"recogniser phase {name}")

    async def window(self):
        for name in F.SEGMENTS:
            await self.phase(name)
            if name == "b2":
                self.unit = (await self.b.ram_read(F.FEAT + 108, 1))[0]

    async def result(self):
        if not (await self.b.read(0x61, pop=False)) & 0x80:
            return None
        await self.b.write(0x6D, 0x80)
        return await self.b.read(0x4F)


# ======================================================================
# Taps: pin samples for sigrok, only while a step runs
# ======================================================================

class Tap(sigrok.Trace):
    def __init__(self, bench):
        super().__init__(bench)
        self.on = False

    def step(self, wires):
        if self.on:
            super().step(wires)


SIGROK_PARITY = {"N": "none", "E": "even", "O": "odd"}


def uart_options(p):
    return {"baudrate": int(round(p["baud"])), "data_bits": p["data_bits"],
            "parity": SIGROK_PARITY[p["parity"]], "stop_bits": float(p["stop_bits"] or 1)}


def sigrok_uart(samples, bit, opts):
    """(bytes, problems) of sigrok's uart decoder on one trace bit."""
    res = sigrok.decode("uart", samples, {"rx": bit}, CLK_HZ, opts)
    data = [int(t, 16) for t in sigrok.texts(res, "rx-data")]
    bad = [d[0] for ss, es, name, kind, d in res
           if kind == "ann" and d[0] in ("rx-parity-err", "rx-warning")]
    return data, bad


def contains(seq, sub):
    n = len(sub)
    return n > 0 and any(seq[i:i + n] == sub for i in range(len(seq) - n + 1))


def trim_recording(rec):
    """The part of a recording the host decodes: from the end of its first
    long pause on (one at least half as long as the longest run at the same
    level), if there is one in its first third, so it does not start in the
    middle of a character; and up to its last edge: record.pasm stops at
    127 edges, so the line after the last one is unknown."""
    iv = rec.intervals
    if len(iv) < 3:
        return rec
    level = lambda j: rec.level0 ^ (j & 1)          # the level during interval j
    m = max(range(1, len(iv)), key=lambda j: iv[j])
    j = next((j for j in range(1, len(iv) // 3 + 1) if level(j) == level(m) and iv[j] >= iv[m] / 2), 0)
    return ad.Recording(level(j), iv[j:], rec.clkdiv, clk_hz=rec.clk_hz, name=rec.name)


def same_bits(det, rec):
    """Is a UART fit flagged weak only because another framing of the same
    length and polarity also passes every frame (7E1 and 8N1, say: every
    7E1 frame is a valid 8N1 frame)? Then any of them puts the same bits on
    the wire, and the repeat is identical whichever is true. The line must
    also rest at its idle level for a whole frame somewhere (else a
    gap-free stream could be some other NRZ code), and no other protocol
    may fit as well."""
    p = det.params
    if any("also fits (" in n for n in det.notes):
        return False
    span = _span(p["data_bits"], p["parity"])
    T, idle = p["bit_clocks"], p["idle_level"]
    rests = [L for lvl, _, L in rec.runs() if lvl == idle]
    if rec.intervals and rec.level0 == idle:
        rests.append(rec.intervals[0] * rec.tick)
    if not rests or max(rests) < (span + 1) * T:
        return False
    alts = []
    for n in det.notes:
        m = re.match(r"framing also consistent with (.*) \(all", n)
        if m:
            alts += [a.strip() for a in m.group(1).split(",")]
    for a in alts:
        m = re.fullmatch(r"(\d)([NEO])", a)
        if not m or _span(int(m.group(1)), m.group(2)) != span:
            return False
    return True


def _span(nb, par):
    return 1 + nb + (par != "N") + 1


# ======================================================================
# The pipeline
# ======================================================================

async def hear_and_repeat(b, pin=SIG_IN, tx=TX_PIN, k=K, attempts=ATTEMPTS, ram=None, log=lambda s: None):
    """Recognise, record, measure, repeat, judge. Returns a dict; its
    "verdict" is "PASS" (repeated and sigrok agrees), "FAIL" (repeated but
    sigrok disagrees) or "REFUSED: <why>"."""
    out = dict(pin_in=f"ui_in[{pin - 8}]", pin_out=f"uo_out[{tx - 8}]")
    tin, tout = b.monitor(Tap(b)), b.monitor(Tap(b))

    # 1. on the chip: the recogniser. Up to `attempts` listens of K windows
    # each, until one answers (a class, not "not sure").
    t0 = b.cycles
    rec = Recogniser(b, pin)
    classes = O.net_of().classes
    answers = []
    for _ in range(attempts):
        await rec.load_model(O.load_ram() if ram is None else ram)
        for _ in range(k):
            await rec.window()
        word = await rec.result()
        cls = None if word is None or word & 7 == O.NO_ANSWER else classes[word & 7]
        votes = None if word is None else f"{word >> 4 & 7}/{word >> 8 & 7}"
        answers.append(f"{cls or 'not sure'} ({votes})")
        log(f"chip recogniser, listen {len(answers)}: {cls or 'not sure'} (votes {votes}), U = {rec.unit} clocks")
        if cls is not None:
            break
    out.update(chip_class=cls or "not sure", chip_votes=votes, chip_listens=answers,
               chip_unit_clocks=rec.unit, clocks_recognise=b.cycles - t0)
    if rec.unit:
        out["chip_baud_estimate"] = round(CLK_HZ / rec.unit)
    if cls != "NRZ":
        out["verdict"] = f"REFUSED: the chip's recogniser says {out['chip_class']}, not NRZ"
        out["clocks"] = b.cycles
        return out

    # 2. on the chip: a recording at a tick from U
    await b.write(0x7A, 0)                           # MAC off: engine 0 is a recorder now
    clkdiv = max(0, round(rec.unit / REC_TICKS_PER_BIT) - 1)
    limit = 3000 * rec.unit

    async def wait():
        t = b.cycles
        while b.cycles - t < limit:
            await b.run(max(256, rec.unit * 4))
            _, left = await b.dma_state(0)
            if left == 0:
                return

    t0 = b.cycles
    tin.on = True
    recs = await ad.capture(b, wait, clkdiv=clkdiv, pins=(pin,))
    tin.on = False
    r0 = recs[0]
    out.update(rec_clkdiv=clkdiv, rec_edges=len(r0), clocks_record=b.cycles - t0,
               recording=dict(level0=r0.level0, intervals=r0.intervals, clkdiv=r0.clkdiv, end=r0.end))

    # 3. on the host: measure and decode the recording
    rec_used = trim_recording(r0)
    out["rec_edges_used"] = len(rec_used)
    det = ad.classify(rec_used)
    p = det.params
    out.update(host_protocol=det.protocol, host_score=round(det.score, 3), host_ambiguous=det.ambiguous,
               host_notes=list(det.notes))
    log(f"host: {det.protocol} score {det.score:.2f} {p.get('framing', '')} "
        f"{p.get('baud', 0):.0f} baud")
    why = None
    if det.protocol != "UART":
        why = f"the host's fit says {det.protocol}, not UART"
    elif det.ambiguous and not same_bits(det, rec_used):
        why = "the host's fit is ambiguous: " + "; ".join(n for n in det.notes if "glitch" not in n)
    elif p["inverted"]:
        why = "an inverted (idle-low) UART: uart_tx_frame sends idle-high only"
    elif len(det.data) < 4:
        why = "fewer than 4 frames passed"
    out.update(baud=round(p["baud"], 1) if "baud" in p else None, std_baud=p.get("std_baud"),
               framing=p.get("framing"), data_bits=p.get("data_bits"), parity=p.get("parity"),
               stop_bits=p.get("stop_bits"), captured=list(det.data) if det.protocol == "UART" else None)
    if why:
        out["verdict"] = "REFUSED: " + why
        out["clocks"] = b.cycles
        return out

    # 4. on the chip: the repeat
    nb, par, stop = p["data_bits"], p["parity"], p["stop_bits"] or 1
    tx_div = max(0, round(CLK_HZ / (TX_TICKS_PER_BIT * p["baud"])) - 1)
    span = nb + (par != "N") + stop
    words = [sum(bit << i for i, bit in enumerate(uart_frame_bits(v, nb, par, stop))) for v in det.data]
    await ad.flush_fifos(b)
    prog = tx_program()
    await b.setup(0, prog, 0, EngineConfig(clkdiv=tx_div, out_base=tx, set_base=tx, set_count=1,
                                           out_right=True, y=span - 1))
    await b.write(A_PIN_SET, 1 << tx)
    bit_clocks = TX_TICKS_PER_BIT * (tx_div + 1)
    tout.on = True
    await b.run(4 * bit_clocks)                      # idle before the first frame
    t0 = b.cycles
    await b.start(1)
    await b.send(0, words)
    # the FIFO holds up to 4 frames and one is on the wire: let them all go
    await b.run(6 * (span + 2) * bit_clocks)
    tout.on = False
    await b.start(0)
    out.update(tx_clkdiv=tx_div, tx_baud=round(CLK_HZ / bit_clocks, 1),
               tx_rate_error_pct=round(100 * (CLK_HZ / bit_clocks / p["baud"] - 1), 2),
               clocks_repeat=b.cycles - t0)

    # 5. the judge: sigrok's uart decoder on both pins
    opts = uart_options(p)
    rep, bad = sigrok_uart(tout.samples, tx, opts)
    orig, _ = sigrok_uart(tin.samples, sigrok.Trace.ui(pin - 8), opts)
    out.update(sigrok_options=opts, sigrok_repeat=rep, sigrok_repeat_problems=bad,
               sigrok_original=orig)
    ok = rep == list(det.data) and not bad and contains(orig, list(det.data))
    out["verdict"] = "PASS" if ok else "FAIL"
    out["clocks"] = b.cycles
    out["_traces"] = (tin.samples, tout.samples)
    log(f"repeat: {len(rep)} bytes, sigrok {'agrees' if ok else 'DISAGREES'}")
    return out


def check_truth(res, truth):
    """Does the result match what the wire really was? (A list of problems.)"""
    bad = []
    if truth["expect"] == "refuse":
        if not res["verdict"].startswith("REFUSED"):
            bad.append(f"expected a refusal, got {res['verdict']}")
        return bad
    if res["verdict"] != "PASS":
        bad.append(f"verdict {res['verdict']}")
        return bad
    if abs(res["baud"] / truth["baud"] - 1) > 0.01:
        bad.append(f"baud {res['baud']} vs {truth['baud']}")
    for k in ("data_bits", "parity", "stop_bits"):
        if res[k] != truth[k]:
            bad.append(f"{k} {res[k]} vs {truth[k]}")
    if not contains(list(truth["stream"]), res["captured"]):
        bad.append("captured bytes are not in what the wire sent")
    return bad


async def run_case(b, name, seed=1, log=lambda s: None):
    """Wire a built-in case to bench b and run the pipeline."""
    idle, edges, truth = make_case(name, seed)
    b.ui(Wire(idle, edges), SIG_IN - 8)
    res = await hear_and_repeat(b, log=log)
    res["case"] = name
    res["truth_problems"] = check_truth(res, truth)
    res["ok"] = not res["truth_problems"]
    return res


# ======================================================================
# The real sigrok-cli on the same samples
# ======================================================================

def sigrok_cli_check(res, outdir, cli="sigrok-cli"):
    """Write both traces as sigrok session files and decode them with the
    real sigrok-cli. Returns {"repeat": bytes, "original": bytes, "ok": bool}."""
    from . import sigrok_cli as SC
    os.makedirs(outdir, exist_ok=True)
    got = {}
    for label, samples, bit in (("original", res["_traces"][0], sigrok.Trace.ui(SIG_IN - 8)),
                                ("repeat", res["_traces"][1], TX_PIN)):
        path = os.path.abspath(os.path.join(outdir, f"{res['case']}.{label}.sr"))
        SC.write_sr(path, samples, CLK_HZ)
        entry = SC.describe("uart", {"rx": bit}, CLK_HZ, res["sigrok_options"], ())
        rows, info = SC.run_cli(entry, path, cli)
        got[label] = [int(r[4], 16) for r in rows if r[3] == "rx-data"]
        got[label + "_problems"] = [r[3] for r in rows if r[3] in ("rx-parity-err", "rx-warning")]
        got[label + "_cmd"] = " ".join(info["cmd"])
    cap = res["captured"]
    got["ok"] = got["repeat"] == cap and not got["repeat_problems"] and contains(got["original"], cap)
    return got


def summary_row(res):
    params = "-" if not res.get("framing") else f"{res['baud']:.0f} baud {res['framing']}"
    return (f"{res['case']:<18} chip: {res['chip_class']:<8} host: {res.get('host_protocol', '-'):<9} "
            f"{params:<22} {res['verdict']}{'' if res['ok'] else '  (WRONG: ' + '; '.join(res['truth_problems']) + ')'}")


def main(argv=None):
    from .bench import ModelBench
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cases", nargs="*", help="case names (default: all)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", help="write results (JSON) and .sr files here")
    ap.add_argument("--sigrok-cli", help="also judge with this sigrok-cli command")
    a = ap.parse_args(argv)
    if a.list:
        for n, (kind, p) in CASES.items():
            print(n, kind, p or "")
        return 0
    rc = 0
    for name in a.cases or list(CASES):
        b = ModelBench()
        res = asyncio.run(run_case(b, name, a.seed, log=lambda s, n=name: print(f"[{n}] {s}")))
        if a.sigrok_cli and res["verdict"] == "PASS":
            res["sigrok_cli"] = sigrok_cli_check(res, a.out or ".", a.sigrok_cli)
            res["ok"] = res["ok"] and res["sigrok_cli"]["ok"]
            print(f"[{name}] sigrok-cli: {'agrees' if res['sigrok_cli']['ok'] else 'DISAGREES'}")
        print(summary_row(res))
        rc |= not res["ok"]
        if a.out:
            os.makedirs(a.out, exist_ok=True)
            with open(os.path.join(a.out, f"{name}.model.json"), "w") as f:
                json.dump({k: v for k, v in res.items() if not k.startswith("_")}, f, indent=1)
    return rc


if __name__ == "__main__":
    sys.exit(main())
