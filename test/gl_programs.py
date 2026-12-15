#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Every shipped firmware program on the signed-off gate-level netlist:
the jobs, the plan, the decoder verdicts and the table (docs/gl-programs.md;
the simulation is test/test_gl_programs.py, the workflow gl-programs.yaml).

    python3 test/gl_programs.py --list                  # jobs and their programs
    python3 test/gl_programs.py --plan N [--rtl results.xml] [--only "job ..."]   # N shards (JSON)
    python3 test/gl_programs.py --decode OUT            # decoder verdicts on OUT/*.gl.trace.gz
    python3 test/gl_programs.py --table OUT [--md] [--partial]   # one row per program
      (--partial: a run of some jobs only; rows for the programs they load)

Jobs:
  * every protocol scenario in sw/pemu/scenarios.py (SCENARIOS) that loads
    a program from sw/programs, except the long BERT runs (SLOW);
  * the exact scenario call of each of the 27 sigrok decoder checks in
    sw/pemu/independent.py (CHECKS), where it differs from the plain
    scenario (other arguments, or clocks kept running after it returns);
    the check itself then judges the gate-level trace (--decode);
  * EXTRA: the programs no scenario loads, each driven by the repo's own
    bench code for it (autobaud, the DMX512 -> WS2812 bridge, the reflex
    program, the 1-bit DAC, the band, the synthwave VGA scene with its car,
    the stream-format I2C master).
Not run: the superoptimiser variants (*_min.pasm), which are firmware
experiments next to the shipped programs they shrink, not shipped
programs themselves (their headers say so).
"""

import argparse
import functools
import glob
import gzip
import json
import os
import random
import statistics
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "sw")]

PROGRAMS = os.path.join(ROOT, "sw", "programs")
SLOW = {"bert_long_run", "bert_jitter", "bert_frequency_offset"}   # as gl-timed.yaml


def shipped():
    """Every sw/programs/*.pasm except the superoptimiser variants
    (*_min.pasm), read from the directory, not a hand list."""
    return sorted(f[:-5] for f in os.listdir(PROGRAMS)
                  if f.endswith(".pasm") and not f.endswith("_min.pasm"))


# ----- programs no scenario loads -----

async def x_autobaud(b):
    """autobaud.pasm: a 1 Mbaud 0x55 sync byte then 8 bytes, the sender
    2% slow with 1 clock of jitter (test_autobaud_rtl.py's case 4)."""
    from pemu import autobaud as ab
    from pemu.scenarios import program
    period = ab.CLK_HZ / (1_000_000 * 0.98)
    rng = random.Random(1_000_000)
    data = [rng.randrange(256) for _ in range(8)]
    words, level = await ab.run(b, program("autobaud"), period, data, 1.0, 0, seed=7)
    assert abs(words[0] - period) <= ab.tolerance(1.0), words[0]
    assert words[1:] == data and level == 0, (words, data)


async def x_dmx_bridge(b):
    """dmx_bridge_rx.pasm + ws2812_bridge.pasm: DMX512 in, WS2812 out
    through the packet RAM, random case 101 (3 frames), checked by
    dmx_bridge.check (test_bridge_rtl.py's case a)."""
    from pemu import dmx_bridge as D
    # dmx_bridge.RestartWatch starts the DMX source a fixed number of clocks
    # after the engines' restart pulse, which it reads from the RTL or the
    # model; the netlist has no such net. The lockstep model's pulse is the
    # same clock (compared every clock), so both levels get the same stimulus.
    b.core = b.model
    try:
        await D.case_on(b, 101, 3)
    finally:
        del b.core


async def x_can_bridge(b):
    """can_bridge_rx.pasm + uart_tx_bridge.pasm: CAN in (acknowledged),
    UART out through the packet RAM, random case 201 at 1 Mbit/s (6
    frames), checked by can_bridge.check (test_bridge_rtl.py's CAN case)."""
    from pemu import can_bridge as C
    b.core = b.model        # as x_dmx_bridge: the restart pulse from the lockstep model
    try:
        await C.case_on(b, 201, 6, 1_000_000)
    finally:
        del b.core


class _Toggle:
    """A ui_in device: a level that flips at seeded random clocks."""

    def __init__(self, seed, lo=4, hi=40):
        self.rng, self.lo, self.hi = random.Random(seed), lo, hi
        self.v, self.left, self.flips = 1, 20, 0

    def step(self, wires):
        self.left -= 1
        if self.left <= 0:
            self.v ^= 1
            self.flips += 1
            self.left = self.rng.randint(self.lo, self.hi)
        return self.v


async def x_reflex(b):
    """reflex.pasm (with reflexbench's busy loop on engine 1): IN toggled at
    random clocks 4-40 apart while the host writes engine 1's unused program
    memory; OUT must follow IN, inverted."""
    from pemu import reflexbench as rb
    inp = b.ui(_Toggle(11), rb.IN_PIN - 8)
    for a, v in rb.setup_writes():
        await b.write(a, v)
    rng = random.Random(5)
    for _ in range(12):
        await b.write_burst(rb.UNUSED, [rng.randrange(1 << 16) for _ in range(2)])
        await b.run(rng.randint(40, 160))
    assert inp.flips > 50, inp.flips


async def x_dac(b):
    """dac.pasm: the 1-bit DAC playing 4 ms of a 1 kHz tone (second-order
    sigma-delta words) from the packet-RAM ring, the host refilling it."""
    import math
    from pemu import dac
    n = int(dac.bit_rate() * 0.004)
    x = [0.5 * math.sin(2 * math.pi * 1000 * k / dac.bit_rate()) for k in range(n)]
    words = dac.pack(dac.sigma_delta_2(x))
    written = await dac.start(b, words)
    await dac.feed(b, words, written)
    await b.run(2000)


async def x_band(b):
    """edges.pasm on engines 0 and 1, drums.pasm on engine 2 (band.configs):
    four voices of short square-wave stretches each, and a hi-hat hit."""
    from pemu import band
    from pemu.model import A_PIN_OE
    from pemu.scenarios import program
    await b.write(A_PIN_OE, 0xFF)
    for e, name in enumerate(("edges", "edges", "drums")):
        await b.setup(e, program(name), 0, band.configs(0)[e])
    v = [[(t, (t // p) & 1) for t in range(0, 600, p)] for p in (37, 53, 71, 97)]
    w0, _ = band.edge_words(v)
    w1, _ = band.edge_words(v[::-1])
    for e, w in ((0, w0[:6]), (1, w1[:6]), (2, [3 << 14 | 1])):
        for word in w:
            await b.push(e, word)
    await b.start(7)
    await b.run(band.DRUM_TICKS[3] + 3 * band.GAP_UNIT)


async def x_vga_scene(b):
    """vga_scene.pasm and vga_car.pasm with vga_sync.pasm: the synthwave
    design (sw/designs/synthwave.json), one whole frame, decoded as VGA and
    compared with the design's own expected frame."""
    from pemu import vga, video
    d = video.Design.load(os.path.join(ROOT, "sw", "designs", "synthwave.json"))
    await d.setup(b)
    mon = b.monitor(vga.VgaMonitor())
    await b.run(2 * vga.FRAME_CLOCKS - 2000)
    frames, problems = vga.decode(mon.samples)
    assert not problems, problems[:5]
    assert frames and frames[0] == d.expected(0), "frame 0 differs from the design"


async def x_i2c_stream(b):
    """i2c_stream.pasm with its host encoder (sw/pemu/i2c_stream.py), the
    scenario of sw/tests/test_i2c_stream.py: a 4-byte write, a pointer write
    + repeated START + 3-byte read (ACK, ACK, NACK), a NAKed address; the
    target stretches SCL by 7 clocks."""
    from pemu import scenarios as sc
    from pemu.i2c_stream import Encoder, decode
    from pemu.model import A_FLAGS
    from pemu.periph import I2cTarget
    from pemu.scenarios import program
    from pemu.spec_audit import i2c_stream_cfg

    async def play(enc, marks):
        tx, rx = enc.words(), []
        for i in range(0, len(tx), 4):
            await b.send(0, tx[i:i + 4], polls=1_000_000)
            rx += await b.drain(0, len(tx[i:i + 4]), 1_000_000)
        return decode(rx, marks)

    dev = b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50, stretch=7))
    await b.setup(0, program("i2c_stream"), 0, i2c_stream_cfg(1))
    await b.start(1)
    enc = Encoder()
    res = await play(enc, enc.transaction(0x50, write=bytes([0x10, 0xDE, 0xAD, 0xBE])))
    assert [r >> 1 for r in res] == [0xA0, 0x10, 0xDE, 0xAD, 0xBE], res
    assert [r & 1 for r in res] == [0] * 5, res
    assert dev.mem[0x10:0x13] == [0xDE, 0xAD, 0xBE]
    res = await play(enc, enc.transaction(0x50, write=b"\x10", read=3))
    assert [r >> 1 for r in res] == [0xA0, 0x10, 0xA1, 0xDE, 0xAD, 0xBE], res
    assert [r & 1 for r in res] == [0, 0, 0, 0, 0, 1], res
    res = await play(enc, enc.transaction(0x42))
    assert res == [0x42 << 2 | 1], res
    await b.run(200)
    assert dev.log.count("start") == 4 and dev.log.count("stop") == 3, dev.log
    assert (await b.read(A_FLAGS)) & 2 == 0


EXTRA = {   # job -> (call, clocks estimate)
    "x_autobaud": (x_autobaud, 30_000),
    "x_dmx_bridge": (x_dmx_bridge, 120_000),
    "x_can_bridge": (x_can_bridge, 130_000),
    "x_reflex": (x_reflex, 10_000),
    "x_dac": (x_dac, 200_000),
    "x_band": (x_band, 45_000),
    "x_vga_scene": (x_vga_scene, 850_000),
    "x_i2c_stream": (x_i2c_stream, 40_000),
}


# ----- the decoder checks' scenario calls -----

class _Got(Exception):
    pass


@functools.lru_cache(None)
def check_calls():
    """{protocol: (scenario call, after)} of each check in independent.CHECKS,
    found by running the check with its record() replaced."""
    from pemu import independent as ind
    out = {}
    orig = ind.record
    for proto, _scen, _pd, fn in ind.CHECKS:
        if proto == "USB LS device":
            continue        # runs its own bench (see jobs())
        got = []

        def rec(s, after=0, got=got):
            got.append((s, after))
            raise _Got()
        ind.record = rec
        try:
            fn()
        except _Got:
            pass
        finally:
            ind.record = orig
        if got:
            out[proto] = got[0]
    return out


def _slug(s):
    return "".join(c if c.isalnum() else "_" for c in s.lower()).strip("_")


@functools.lru_cache(None)
def jobs():
    """{job: {"call", "after", "check", "clocks"}} (clocks: an estimate, or
    None to take it from an RTL run)."""
    from pemu.scenarios import SCENARIOS
    out = {}
    for s in SCENARIOS:
        if s.__name__ in SLOW or s.__name__ in ("check_id", "program_memory"):
            continue        # the two without a program file
        out[s.__name__] = {"call": s, "after": 0, "check": None, "clocks": None}
    for proto, (call, after) in check_calls().items():
        name = getattr(call, "__name__", None)
        if name in out and after == 0 and not isinstance(call, functools.partial):
            out[name]["check"] = proto
        else:
            out["dec_" + _slug(proto)] = {"call": call, "after": after, "check": proto,
                                          "clocks": 50_000}
    # check_usb_device runs usbdev.usb_device_enum itself (seed 1, short
    # timing: the scenario as it is) and needs the host's log of transfers
    if "usb_device_enum" in out:
        out["usb_device_enum"]["check"] = "USB LS device"
    for name, (call, clocks) in EXTRA.items():
        out[name] = {"call": call, "after": 0, "check": None, "clocks": clocks}
    return out


# ----- plan -----

def plan(n, rtl_xml=None, only=None):
    ns = {}
    if rtl_xml and os.path.exists(rtl_xml):
        for c in ET.parse(rtl_xml).getroot().iter("testcase"):
            if c.get("sim_time_ns"):
                ns[c.get("name").removeprefix("test_")] = float(c.get("sim_time_ns")) / 20
    med = statistics.median(ns.values()) if ns else 20_000
    js = jobs()
    if only:
        unknown = set(only) - set(js)
        assert not unknown, f"no such job: {sorted(unknown)}"
        js = {j: js[j] for j in only}
    w = {j: (js[j]["clocks"] or ns.get(j, med)) + 2_500 for j in js}   # + overhead
    n = min(n, len(js))
    bins = [[0, []] for _ in range(n)]
    for j in sorted(js, key=lambda j: -w[j]):
        b = min(bins, key=lambda b: b[0])
        b[0] += w[j]
        b[1].append(j)
    return [{"shard": i, "n": len(b[1]), "kclocks": round(b[0] / 1000),
             "jobs": " ".join(b[1]),
             "filter": r"test_gl_programs\.test_glp_(" + "|".join(b[1]) + r")\Z"}
            for i, b in enumerate(bins)]


# ----- decode -----

def _read_rle(path):
    out = []
    with gzip.open(path, "rt") as f:
        for ln in f:
            v, k = ln.split()
            out.extend([int(v, 16)] * int(k))
    return out


def decode(outdir, level="gl"):
    """Run each decoder check on the `level` trace of its job. Writes
    <job>.<level>.decode.json; returns {job: verdict}."""
    from pemu import independent as ind
    js = jobs()
    by_proto = {proto: (s, pd, fn) for proto, s, pd, fn in ind.CHECKS}
    res = {}
    for job, j in js.items():
        if not j["check"]:
            continue
        path = os.path.join(outdir, f"{job}.{level}.trace.gz")
        if not os.path.exists(path):
            continue
        trace = _read_rle(path)
        _s, pd, fn = by_proto[j["check"]]
        saved = (ind.record, ind.ModelBench, ind.asyncio.run)
        ind.record = lambda s, after=0, trace=trace: trace
        if j["check"] == "USB LS device":
            # the check runs the scenario on its own bench: hand it the
            # gate-level trace and the host log of the same run instead
            log = json.load(open(os.path.join(outdir, f"{job}.{level}.json")))["usb_host_log"]

            class _Bench:
                def monitor(self, tr, trace=trace):
                    tr.samples = trace
                    return tr

            def _run(coro, log=log):
                coro.close()
                return type("Host", (), {"log": [tuple(x) for x in log]})(), None
            ind.ModelBench = _Bench
            ind.asyncio.run = _run
        try:
            summary, ok = fn(), True
        except Exception as e:      # noqa: BLE001 - a FAIL verdict
            summary, ok = f"{type(e).__name__}: {e}", False
        finally:
            ind.record, ind.ModelBench, ind.asyncio.run = saved
        r = {"job": job, "level": level, "check": j["check"], "decoder": pd,
             "verdict": "PASS" if ok else "FAIL", "summary": str(summary)[:300]}
        json.dump(r, open(os.path.join(outdir, f"{job}.{level}.decode.json"), "w"), indent=1)
        res[job] = r
        print(f"{r['verdict']}  {job:28} {pd:32} {r['summary'][:100]}")
    return res


# ----- table -----

def table(outdir, md=False, partial=False):
    """One row per shipped program: the jobs that ran it, clocks and pin
    edges compared on the gate level, mismatches, decoder verdicts."""
    res = {}
    for f in glob.glob(os.path.join(outdir, "*.json")):
        r = json.load(open(f))
        if "level" in r and "job" in r:
            kind = "decode" if f.endswith(".decode.json") else r["level"]
            res.setdefault(r["job"], {})[kind] = r
    rows, bad, missing = [], [], []
    for p in shipped():
        js = sorted(j for j, r in res.items()
                    if p in (r.get("gl") or r.get("rtl") or {}).get("programs", []))
        if not js:
            missing.append(p)
            if partial:
                continue
        gl = [res[j].get("gl") for j in js]
        clocks = sum(g["clocks_compared"] for g in gl if g)
        edges = sum(g["edges_compared"] for g in gl if g)
        mism = sum(1 for g in gl if not g or not g["match"] or g["crashed"]
                   or not (g["vs_rtl"] or {}).get("match"))
        rtl_bad = sum(1 for j in js if not res[j].get("rtl", {}).get("match"))
        decs = [res[j]["decode"] for j in js if "decode" in res[j]]
        dec = (", ".join(sorted({f"{d['decoder']} {d['verdict']}" for d in decs})) or "-")
        rows.append((p, len(js), clocks, edges, mism, rtl_bad, dec))
        if not js or mism or rtl_bad or any(d["verdict"] != "PASS" for d in decs):
            bad.append(p)
    if md:
        print("| program | jobs | clocks compared (gates) | pin edges compared | jobs with a mismatch | RTL lockstep failures | decoder |")
        print("|---|---:|---:|---:|---:|---:|---|")
        for r in rows:
            print(f"| {r[0]} | {r[1]} | {r[2]:,} | {r[3]:,} | {r[4]} | {r[5]} | {r[6]} |")
    else:
        for r in rows:
            print(f"{r[0]:22} {r[1]:3} jobs {r[2]:>11,} clocks {r[3]:>10,} edges  "
                  f"mismatch {r[4]}  rtl {r[5]}  {r[6]}")
    gl_all = [r["gl"] for r in res.values() if "gl" in r]
    tot_c = sum(g["clocks_compared"] for g in gl_all)
    tot_e = sum(g["edges_compared"] for g in gl_all)
    n_bad = sum(1 for g in gl_all if not g["match"] or g["crashed"] or not (g["vs_rtl"] or {}).get("match"))
    decs = [r["decode"] for r in res.values() if "decode" in r]
    n_dec = sum(d["verdict"] == "PASS" for d in decs)
    want = len(res) if partial else len(jobs())
    summary = {"partial": partial, "shipped": len(shipped()),
               "programs": len(rows), "programs_ok": len(rows) - len(bad), "bad": bad,
               "missing": [] if partial else missing,
               "jobs": want, "jobs_gl": len(gl_all), "jobs_gl_mismatch": n_bad,
               "clocks_compared": tot_c, "edges_compared": tot_e,
               "decoder_checks": len(decs), "decoder_pass": n_dec}
    print(("\n**" if md else "\n") + f"{summary['programs_ok']}/{summary['programs']} programs; "
          f"{len(gl_all)}/{want} jobs on gates, {n_bad} with a mismatch; "
          f"{tot_c:,} clocks and {tot_e:,} pin edges compared with the model; "
          f"decoders {n_dec}/{len(decs)} PASS" + ("**" if md else ""))
    json.dump(summary, open(os.path.join(outdir, "summary.json"), "w"), indent=1)
    if summary["missing"]:
        print("not run on the gates (no job loads them): " + ", ".join(missing))
    return 0 if not bad and rows and len(gl_all) == want else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--plan", type=int)
    ap.add_argument("--rtl")
    ap.add_argument("--only", default="", help="space-separated jobs (--plan)")
    ap.add_argument("--partial", action="store_true", help="--table of a --only run")
    ap.add_argument("--decode")
    ap.add_argument("--level", default="gl")
    ap.add_argument("--table")
    ap.add_argument("--md", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        for j, d in jobs().items():
            print(f"{j:28} after={d['after']:<6} check={d['check']}")
        print(len(jobs()), "jobs")
    if a.plan:
        print(json.dumps({"include": plan(a.plan, a.rtl, a.only.split() or None)}))
    if a.decode:
        r = decode(a.decode, a.level)
        return 0 if all(v["verdict"] == "PASS" for v in r.values()) else 1
    if a.table:
        return table(a.table, a.md, a.partial)
    return 0


if __name__ == "__main__":
    sys.exit(main())
