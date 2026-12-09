"""Blind programs on the real board, judged by sigrok (BOARD-BLIND.md).

    cd stranger
    python3 board_blind.py list
    python3 board_blind.py model [NAME ...] --out DIR   # dry run: the model, no board
    python3 board_blind.py run   [NAME ...] --out DIR   # Basys 3 + XIAO RP2040

Each NAME is a folder stranger/<NAME>/ holding a blind attempt (round 3:
`uart`; round 4: `ir_rc5-r4`). The attempt is loaded by judge.py's own
code path: the same attempt.py, unchanged, seeded with judge.beacon_for(NAME)
exactly as its round's judge seeded it, so the host sends the same data.
The scenario then runs against a bench whose host accesses go to the board
(over the FPGA's serial bridge) instead of the Python model.

Only one difference from the round, the pin remap: the XIAO watches PEMU
pin 7 (Pmod JA10, XIAO GP3) only. Every host write that names a pin is
rewritten from the attempt's pin P to pin 7:
  - engine PINMAP (0x42/0x52): each of OUT_BASE, SET_BASE, SIDE_BASE,
    IN_BASE equal to P becomes 7;
  - engine PINCFG (0x43/0x53): JMP_PIN equal to P becomes 7;
  - PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE: bit P moves to bit 7.
Pin 7 is uio[7] (bidirectional, Basys 3 pull-up). When P is 8-14 (uo_out,
always driven) the runner also writes PIN_OE = 1 << 7 once after reset, and
keeps bit 7 set in any later PIN_OE write, so pin 7 is always driven as P
was. The programs (.pasm) are not touched; pin numbers there are relative
to the bases.

Device models the attempt attaches (b.gpio/b.ui) are not on the board:
they are accepted and never stepped. The dry run does the same, so it shows
whether an attempt's verdict depends on them.

Capture: "stream" (pin 7 sampled every 256 x 5 ns = 1.28 us, streamed over
USB, no trigger, every sample measured) or "capture" (triggered buffer,
10 ns, up to 360,000 samples; 64 idle samples are added in front, the only
samples not measured). The trace is cut to 20 ms before the first edge and
20 ms after the last (measured samples only). Verdict: judge.py's rule,
unchanged: the decoder's texts of ANNOTATION equal the scenario's list and
no annotation class names a warning or error. The samplerate given to the
decoder is the XIAO's rate x SAMPLERATE / 50 MHz: the attempt's own clock
declaration (ir_nec declares a 1 MHz chip clock and was judged time-scaled
in its round; the same scaling applies here).

Each attempt writes DIR/<NAME>.sr, DIR/<NAME>.json, and an entry in
DIR/manifest.json with want/annotation, so
`python3 -m pemu.sigrok_cli compare DIR/manifest.json` (board-capture.yaml)
applies the same verdict with the real sigrok-cli.

The dry run ("model") runs the same code on the Python model with the board's
conditions: reset strap high, no devices, host latency (a posted write
3,000 clocks = 60 us of serial link, a read 50,000 clocks = 1 ms of USB round
trip), then resamples pin 7 exactly as the XIAO would.
"""
import argparse
import asyncio
import base64
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.join(HERE, "..", "sw")
sys.path.insert(0, HERE)
sys.path.insert(0, SW)
import judge as J                                     # noqa: E402  the round's judge
from pemu import sigrok, sigrok_cli                   # noqa: E402
from pemu.bench import ModelBench                     # noqa: E402
from pemu.hostapi import HostApi                      # noqa: E402
from pemu.model import (A_BANK, A_PIN_CLR, A_PIN_LATE, A_PIN_OE, A_PIN_OUT,  # noqa: E402
                        A_PIN_SET, R_PINCFG, R_PINMAP, Core)

CLOCK = 50e6
PIN = 7                       # PEMU pin 7 = JA10 = XIAO GP3
XIAO_GPIO = 3
XIAO_NS = 5.0
PAD = 64
EDGE_MARGIN_S = 0.020
WRITE_CLOCKS, READ_CLOCKS = 3_000, 50_000     # dry run: host latency on the board

# The one-pin blind attempts and how each is captured (BOARD-BLIND.md).
# mode, XIAO divider (x 5 ns), trigger level (capture), notes. The dividers
# come from the dry run: the coarsest that passes, with margin (BOARD-BLIND.md).
PLAN = {
    "uart":           ("stream", 256, None, ""),
    "dali":           ("stream", 256, None, ""),
    "rgb_led_ws281x": ("capture", 2, 1, "3.6 ms window from the first rising edge"),
    "ir_nec":         ("capture", 128, 0, "time-scaled: the attempt declares a 1 MHz chip clock; "
                       "230 ms window from the first falling edge"),
    "am230x":         ("capture", 64, 0, "open drain on the JA10 pull-up, two engines on one "
                       "line; 115 ms window"),
    "onewire_link":   ("capture", 64, 0, "open drain on the JA10 pull-up; no slave, so no "
                       "presence pulse; 115 ms window"),
}
MASK_REGS = (A_PIN_OUT, A_PIN_OE, A_PIN_SET, A_PIN_CLR, A_PIN_LATE)


def load(name):
    """The attempt module, loaded as judge.judge() loads it."""
    path = os.path.join(HERE, name, "attempt.py")
    spec = importlib.util.spec_from_file_location(f"attempt_{name}", path)
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    return att


# The commit each round's attempts are published at: the runner checks that
# stranger/<NAME>/ is byte-identical to it before running.
ROUND3_COMMIT = "86728abdfdb632e8da06189ea624f7ba53226b1d"
ROUND4_REF = "origin/stranger-round4"


def unchanged(name):
    ref = ROUND4_REF if name.endswith("-r4") else ROUND3_COMMIT
    r = subprocess.run(["git", "diff", "--quiet", ref, "--", os.path.join("stranger", name)],
                       cwd=os.path.join(HERE, ".."))
    return ref, r.returncode == 0


def attempt_pin(att):
    pins = set(att.CHANNELS.values())
    if len(pins) != 1 or min(pins) > 14:
        raise SystemExit(f"{att.__name__}: decoder channels {att.CHANNELS}: not one output pin")
    return pins.pop()


class Remap:
    """Host writes with pin P moved to pin 7 (see the module text)."""

    def __init__(self, p):
        self.p, self.bank = p, 0
        self.log = []                 # (addr, value as the attempt wrote it, value sent)

    def mask(self, v):
        if self.p == PIN:
            return v
        return (v & ~(1 << self.p) & ~(1 << PIN)) | ((v >> self.p) & 1) << PIN

    def __call__(self, addr, v):
        out = v
        if addr == A_BANK:
            self.bank = v
        elif 0x40 <= addr < 0x60 and not self.bank & 2:
            off = addr & 15
            if off == R_PINMAP:
                out = 0
                for k in range(4):
                    f = v >> 4 * k & 15
                    out |= (PIN if f == self.p else f) << 4 * k
            elif off == R_PINCFG and (v >> 12 & 15) == self.p:
                out = (v & 0x0FFF) | PIN << 12
        elif 0x40 <= addr < 0x60 and (addr & 15) == 0 and self.bank & 2:
            if (v & 15) == self.p:                       # LINECFG.RX_PIN
                out = (v & ~15) | PIN
        elif addr in MASK_REGS:
            out = self.mask(v)
            if addr == A_PIN_OE and self.p >= 8:
                out |= 1 << PIN
        if out != v:
            self.log.append((addr, v, out))
        return out

    def first(self):
        """Writes after reset, before the attempt's: pin 7 driven if P was."""
        return [(A_PIN_OE, 1 << PIN)] if self.p >= 8 else []


# ---------------------------------------------------------------- benches

class Pin7(object):
    """Monitor: (clock, level) of every change on pin 7."""

    def __init__(self):
        self.t, self.last, self.edges = 0, None, []

    def step(self, wires):
        v = wires >> PIN & 1
        if v != self.last:
            self.edges.append((self.t, v))
            self.last = v
        self.t += 1


class DryBench(ModelBench):
    """The model with the board's conditions (module text)."""

    def __init__(self, remap):
        super().__init__(Core(strap=1))
        self.remap, self.writes, self.reads = remap, 0, 0
        self.pin7 = Pin7()
        self.monitors.append(self.pin7)

    def gpio(self, dev):
        return dev                     # not on the board

    def ui(self, dev, ui_bit):
        return dev

    async def raw_write(self, addr, value):
        await ModelBench.write(self, addr, value)
        await self.run(WRITE_CLOCKS)

    async def write(self, addr, value):
        self.writes += 1
        await self.raw_write(addr, self.remap(addr, value))

    async def read(self, addr, pop=True):
        self.reads += 1
        await self.run(READ_CLOCKS)
        return await ModelBench.read(self, addr, pop)


class BoardBench(HostApi):
    """HostApi over the Basys 3 (sw/pemu/fpga.py SerialLink)."""

    def __init__(self, chip, remap):
        self.chip, self.remap = chip, remap
        self.writes = self.reads = 0
        self.t0 = time.monotonic()

    @property
    def cycles(self):
        return int((time.monotonic() - self.t0) * CLOCK)

    def gpio(self, dev):
        return dev

    def ui(self, dev, ui_bit):
        return dev

    def monitor(self, dev):
        return dev

    async def raw_write(self, addr, value):
        self.chip.write(addr, value)

    async def write(self, addr, value):
        self.writes += 1
        self.chip.write(addr, self.remap(addr, value))

    async def read(self, addr, pop=True):
        self.reads += 1
        return self.chip.read(addr)

    async def run(self, n):
        time.sleep(n / CLOCK)

    async def run_until(self, cond, limit=1_000_000):
        raise NotImplementedError("run_until needs the model")


async def play(b, remap, att, rng):
    for a, v in remap.first():
        await b.raw_write(a, v)
    return list(await att.scenario(b, rng))


# ---------------------------------------------------------------- traces

def resample(edges, end, ts_ns, start_clock=0, n=None):
    """Pin 7 as the XIAO sees it: sample i at start + i * ts."""
    clk_ns = 1e9 / CLOCK
    if n is None:
        n = int((end - start_clock) * clk_ns / ts_ns)
    out, k, lv = [], 0, 1
    while k < len(edges) and edges[k][0] <= start_clock:
        lv = edges[k][1]
        k += 1
    for i in range(n):
        c = start_clock + i * ts_ns / clk_ns
        while k < len(edges) and edges[k][0] <= c:
            lv = edges[k][1]
            k += 1
        out.append(lv)
    return out


def cut(levels, ts_ns):
    """Measured samples from 20 ms before the first edge to 20 ms after the last."""
    ch = [i for i in range(1, len(levels)) if levels[i] != levels[i - 1]]
    if not ch:
        return levels, 0
    m = int(EDGE_MARGIN_S * 1e9 / ts_ns)
    a, z = max(0, ch[0] - m), min(len(levels), ch[-1] + m)
    return levels[a:z], a


def judge_trace(name, att, levels, ts_ns, want, crashed, out, meta):
    rate = 1e9 / ts_ns * (att.SAMPLERATE / CLOCK)
    trace = [lv << PIN for lv in levels]
    chans = {k: PIN for k in att.CHANNELS}
    res = sigrok.decode(att.DECODER, trace, chans, rate, getattr(att, "OPTIONS", {}),
                        getattr(att, "STACK", ()))
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [(ss, d[0], d[1][0]) for ss, es, nm, kind, d in res
           if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    ok = got == want and not bad and crashed is None
    call = {"pd": att.DECODER, "trace": trace, "channels": chans, "samplerate": rate,
            "options": getattr(att, "OPTIONS", {}), "stack": list(getattr(att, "STACK", ())),
            "_results": res, "used": [f"*={att.ANNOTATION}"]}
    entry = sigrok_cli.save_call(out, name, call, {
        "check": f"{name}: {meta['source']}", "want": want, "annotation": att.ANNOTATION,
        "standin_verdict": "PASS" if ok else "FAIL", "board": meta["source"].startswith("board")})
    k = 0
    for t in got:
        if k < len(want) and t == want[k]:
            k += 1
    meta.update(verdict="PASS" if ok else "FAIL", expected=len(want), in_order=k,
                decoded=len(got), problems=bad[:5], samples=len(trace), samplerate_given=rate,
                crashed=crashed)
    if not ok:
        meta.update(want_head=want[:12], got_head=got[:12])
    return entry


# ---------------------------------------------------------------- the XIAO

def probe_cmd(port, cfg):
    with open(os.path.join(SW, "xiao", "probe.py")) as f:
        src = f.read()
    path = os.path.join(tempfile.mkdtemp(prefix="boardblind-"), "probe_run.py")
    with open(path, "w") as f:
        f.write("CFG = " + repr(cfg) + "\n" + src)
    return ["mpremote", "connect", port, "run", path]


class Xiao(threading.Thread):
    """Reads the probe's output in the background while the scenario runs."""

    def __init__(self, port, cfg):
        super().__init__(daemon=True)
        self.p = subprocess.Popen(probe_cmd(port, cfg), stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True)
        self.armed = threading.Event()
        self.chunks, self.seqs, self.data, self.res, self.other = [], [], bytearray(), None, []

    def run(self):
        for line in self.p.stdout:
            line = line.strip()
            if line == "ARMED":
                self.armed.set()
            elif line.startswith("S "):
                _, n, b = line.split(" ", 2)
                self.seqs.append(int(n))
                self.chunks.append(base64.b64decode(b))
            elif line.startswith("DATA "):
                self.data += base64.b64decode(line[5:])
            elif line.startswith("RESULT "):
                self.res = json.loads(line[7:])
            elif line:
                self.other.append(line)
        self.p.wait()

    def finish(self, timeout):
        self.join(timeout)
        if self.res is None:
            self.p.kill()
            raise RuntimeError("XIAO gave no result: " + " | ".join(self.other[-10:]) +
                               self.p.stderr.read())
        return self.res


def stream_levels(chunks):
    out = []
    for c in chunks:
        for i in range(0, len(c), 4):
            w = int.from_bytes(c[i:i + 4], "little")
            out.extend((w >> (31 - k)) & 1 for k in range(32))
    return out


def capture_levels(data):
    out = []
    for i in range(0, len(data), 4):
        w = int.from_bytes(data[i:i + 4], "little")
        out.extend((w >> (27 - 3 * k)) >> 2 & 1 for k in range(10))   # bit 2 = GP3
    return out


# ---------------------------------------------------------------- one attempt

def one(name, a, chip=None, link=None):
    ref, same = unchanged(name)
    if not same:
        raise RuntimeError(f"stranger/{name} differs from {ref}: not the blind attempt")
    att = load(name)
    p = attempt_pin(att)
    base = name[:-3] if name.endswith("-r4") else name
    mode, xdiv, trig, note = PLAN.get(name) or PLAN.get(base) or ("stream", 256, None, "")
    mode, xdiv = a.mode or mode, a.div or xdiv
    if mode == "capture" and trig is None:
        trig = 0
    meta_trig = trig
    ts = xdiv * XIAO_NS
    remap = Remap(p)
    rng = J.random.Random(f"{name}:{J.beacon_for(name)}")
    meta = {"name": name, "attempt_ref": ref, "decoder": att.DECODER, "seed": f"{name}:{J.beacon_for(name)}",
            "attempt_pin": p, "mode": mode, "trig_level": meta_trig, "xiao_div": xdiv, "ts_ns": ts, "note": note,
            "declared_samplerate": att.SAMPLERATE}
    crashed = None
    t0 = time.time()
    if a.cmd == "model":
        b = DryBench(remap)
        try:
            want = asyncio.run(play(b, remap, att, rng))
        except Exception as e:                       # noqa: BLE001  a FAIL, as in judge.py
            traceback.print_exc()
            crashed, want = f"scenario raised {e!r}", [f"<{name}: scenario raised>"]
        edges, end = b.pin7.edges, b.cycles
        meta["source"] = "model (board conditions), resampled as the XIAO samples"
        with open(os.path.join(a.out, name + ".edges.json"), "w") as f:
            json.dump({"end": end, "edges": edges}, f)
        meta["model_clocks"] = end
        meta["board_seconds_est"] = round(end / CLOCK, 3)
        if mode == "capture":
            m0 = next((t for (t, lv), (_, prev) in zip(edges[1:], edges)
                       if lv == trig and prev != trig), None)
            n = 360_000
            levels = [1 - trig] * PAD + resample(edges, end, ts, m0 or 0, n)
            meta["capture_span_needed_ms"] = round((edges[-1][0] - (m0 or 0)) / CLOCK * 1e3, 3)
            meta["capture_window_ms"] = round(n * ts / 1e6, 3)
            first = 0
        else:
            levels, first = cut(resample(edges, end, ts), ts)
    else:
        secs = a.seconds or PLAN_SECONDS.get(name, 20)
        link.reset()
        if mode == "stream":
            x = Xiao(a.xiao_port, {"mode": "stream", "pin": XIAO_GPIO, "div": xdiv,
                                   "seconds": secs})
        else:
            x = Xiao(a.xiao_port, {"mode": "capture", "mhz": 200, "trig_pin": XIAO_GPIO,
                                   "trig_level": trig, "div": xdiv, "words": 36_000,
                                   "wait_s": secs})
        x.start()
        if not x.armed.wait(30):
            raise RuntimeError("XIAO never armed: " + " | ".join(x.other[-5:]))
        b = BoardBench(chip, remap)
        try:
            want = asyncio.run(play(b, remap, att, rng))
        except Exception as e:                       # noqa: BLE001
            traceback.print_exc()
            crashed, want = f"scenario raised {e!r}", [f"<{name}: scenario raised>"]
        link._drain()
        meta["scenario_seconds"] = round(time.time() - t0, 3)
        res = x.finish(secs + 60)
        meta["xiao"] = res
        if res.get("sys_hz") != 200_000_000:
            raise RuntimeError(f"XIAO at {res.get('sys_hz')} Hz")
        if mode == "stream":
            gaps = [s for s, t in zip(x.seqs, x.seqs[1:]) if t != s + 1]
            meta["stream_gaps"] = gaps
            if res.get("overruns") or gaps or (x.seqs and x.seqs[0] != 0):
                crashed = f"XIAO stream lost data: overruns {res.get('overruns')}, gaps {gaps[:3]}"
            if meta["scenario_seconds"] > secs:
                crashed = f"scenario took {meta['scenario_seconds']} s, stream {secs} s"
            levels, first = cut(stream_levels(x.chunks), ts)
        else:
            if not res.get("complete"):
                meta["capture_incomplete"] = True
            levels, first = [1 - trig] * PAD + capture_levels(x.data), 0
            ch = [i for i in range(1, len(levels)) if levels[i] != levels[i - 1]]
            meta["last_edge_fraction"] = round(ch[-1] / len(levels), 4) if ch else None
            if ch and ch[-1] > 0.99 * len(levels):
                meta["window_warning"] = ("edges up to the end of the buffer: the capture may "
                                          "be cut short (rig limit); rerun with a larger --div")
        meta["source"] = "board (Basys 3) captured by XIAO RP2040"
    meta["host_writes"], meta["host_reads"] = b.writes, b.reads
    meta["remapped_writes"] = [[hex(ad), hex(v), hex(o)] for ad, v, o in remap.log[:40]]
    meta["first_sample_kept"] = first
    entry = judge_trace(name, att, levels, ts, want, crashed, a.out, meta)
    meta["wall_s"] = round(time.time() - t0, 1)
    with open(os.path.join(a.out, name + ".json"), "w") as f:
        json.dump(meta, f, indent=1)
    return meta, entry


# board seconds of stream per attempt: the dry run's estimate x 3 + 10 s,
# rounded up (written by `model`, read by `run`); a fallback of 20 s
PLAN_SECONDS = {}
SECONDS_FILE = os.path.join(HERE, "board-blind", "seconds.json")
if os.path.exists(SECONDS_FILE):
    with open(SECONDS_FILE) as _f:
        PLAN_SECONDS = json.load(_f)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 board_blind.py")
    ap.add_argument("cmd", choices=("list", "model", "run"))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--out", help="default stranger/board-blind/model or .../board")
    ap.add_argument("--xiao")
    ap.add_argument("--port", default=os.environ.get("PEMU_PORT"))
    ap.add_argument("--seconds", type=float, help="stream length (default: seconds.json)")
    ap.add_argument("--mode", choices=("stream", "capture"), help="override the plan")
    ap.add_argument("--div", type=int, help="override the plan's XIAO divider")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for n, (mode, div, trig, note) in PLAN.items():
            att = load(n)
            print(f"{n:16s} pin {attempt_pin(att):2d} -> 7  {mode:7s} {div * XIAO_NS:6.0f} ns  {note}")
        return 0
    names = a.names or list(PLAN)
    a.out = a.out or os.path.join(HERE, "board-blind", "model" if a.cmd == "model" else "board")
    os.makedirs(a.out, exist_ok=True)
    chip = link = None
    if a.cmd == "run":
        import glob
        ports = sorted(glob.glob("/dev/cu.usbmodem*"))
        a.xiao_port = a.xiao or (ports[0] if ports else None)
        if not a.xiao_port:
            raise SystemExit("no XIAO found (/dev/cu.usbmodem*)")
        from pemu.fpga import SerialLink, pemu_board
        link = SerialLink(a.port)
        chip = pemu_board.Pemu(link)
        chip.check()
    man_path = os.path.join(a.out, "manifest.json")
    man = {"kind": "board-blind", **sigrok_cli.standin_version(), "entries": []}
    if os.path.exists(man_path):
        with open(man_path) as f:
            man = json.load(f)
    rc = 0
    try:
        for n in names:
            try:
                meta, entry = one(n, a, chip, link)
            except Exception as exc:                 # noqa: BLE001  report, go on
                traceback.print_exc()
                print(f"{n:16s} ERROR {type(exc).__name__}: {exc}", flush=True)
                rc = 1
                continue
            man["entries"] = [e for e in man["entries"] if e["name"] != n] + [entry]
            with open(man_path, "w") as f:
                json.dump(man, f, indent=1)
            if a.cmd == "model":
                secs = PLAN_SECONDS.copy()
                secs[n] = int(meta["board_seconds_est"] * 3 + 10.999)
                os.makedirs(os.path.dirname(SECONDS_FILE), exist_ok=True)
                if not os.path.exists(SECONDS_FILE) or a.out.endswith("model"):
                    with open(SECONDS_FILE, "w") as f:
                        json.dump(secs, f, indent=1, sort_keys=True)
                PLAN_SECONDS.update(secs)
            if meta.get("window_warning"):
                print(f"{n:16s} WARNING {meta['window_warning']}", flush=True)
            print(f"{n:16s} {meta['verdict']}  {meta['in_order']}/{meta['expected']} in order, "
                  f"{len(meta['problems'])} warnings, {meta['samples']} samples at "
                  f"{meta['ts_ns']:.0f} ns ({meta['wall_s']} s)"
                  + (f"  [{meta['crashed']}]" if meta["crashed"] else ""), flush=True)
            if meta["verdict"] != "PASS":
                rc = 1
    finally:
        if link:
            link.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
