"""Replay a real recording into Chronium's Python model, at the chip clock.

The declared resampling rule (the round's pre-registration fixes it):

1. **Lines.** Only the receiver's lines (devices.DEVICES[d]["rx_lines"])
   are replayed; line k drives ui_in[1], ui_in[2], ui_in[3], ui_in[7] for
   k = 0..3 (Basys 3 Pmod JC1..JC4), on the model and on the FPGA alike.
2. **Idle gaps.** A stretch in which none of those lines changes and that
   is longer than the device's gap G (devices.py, gap_ms) is shortened to
   exactly G on the model. On the FPGA it may be any length of at least G
   (the player reloads there). Nothing shorter than G is touched, so every
   edge inside a frame and every gap a receiver may time keeps its length.
3. **Sample and hold.** Chip clock k (50 MHz) sees recorded sample
   floor(k * R / 50 MHz + phase), phase = q / 4 of a sample period,
   q in PHASES = 0, 1, 2, 3. A recorded change at sample s therefore lands
   on chip clock ceil((s - q/4) * 50 MHz / R): within one clock after its
   true time (shifted by the phase). The lab's rates (0.5, 1, 2, 5 MHz)
   are whole divisors of 50 MHz (100, 50, 25, 10 clocks per sample).
4. **Proof per run.** `edge_check` proves the rule on the run lists (same
   edge count per line, every edge within [0, 1) clock of its rule time);
   `observed_check` proves it on what the model's input pins actually
   showed during the judged run (every edge at the same constant offset
   from its rule clock, i.e. tick-exact).

The hand-in API and the host rule are the receive round's (stranger/
receive/rxcommon.py, imported unchanged). One difference, declared: the
hand-in's `info` is {"clocks": n, "messages": None}: the number of
messages in a real recording is not told.

    python3 stranger/realsig/replay.py check REC.sr --device D
    python3 stranger/realsig/replay.py run REC.sr --device D --handin H/handin.py
            [--phase 0|1|2|3|all] [--gt GT.json] [--slow 220] [--out R.json]
    python3 stranger/realsig/replay.py try SIGNAL.txt MSGS.json --device D --handin H/handin.py
            (the programmers' runner: a signal THEY wrote, in samples at the device's rate)
"""
import argparse
import asyncio
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "stranger", "receive"))
sys.path.insert(0, os.path.join(ROOT, "sw"))
import devices                                  # noqa: E402
import srfile                                   # noqa: E402

MODEL_CLOCKS_PER_S = 70_000                     # measured on the Mac, 12 Dec (estimates only)


# ---------------------------------------------------------------- the signal the chip gets

def rx_signal(sr, device):
    """The receiver's lines of recording `sr`, from its own .json channel list."""
    d = devices.DEVICES[device]
    meta_path = os.path.splitext(sr)[0] + ".json"
    chans = (json.load(open(meta_path)).get("channels") if os.path.exists(meta_path) else None) \
        or [f"D{k + 2}" for k in range(len(d["lines"]))]
    return srfile.read_sr(sr, [chans[i] for i in d["rx_lines"]])


def compress_gaps(sig, g):
    """Shorten every run longer than g samples to g. Returns (signal, cuts):
    cuts = [(original start sample, original length, new length)]."""
    lengths = sig.lengths()
    new = np.minimum(lengths, g)
    cuts = [(int(sig.starts[i]), int(lengths[i]), int(g)) for i in np.nonzero(lengths > g)[0]]
    starts = np.concatenate(([0], np.cumsum(new)[:-1]))
    return srfile.Signal(sig.rate, int(new.sum()), sig.names, starts, sig.values), cuts


def to_pins(values, n_lines):
    out = np.zeros_like(values)
    for k in range(n_lines):
        out |= ((values >> k) & 1) << devices.PIN_BITS[k]
    return out


class TickRuns:
    """The sample-and-hold rule at phase q/4: run starts in chip clocks."""

    def __init__(self, sig, q=0, clock=devices.CHIP_CLOCK):
        if not 0 <= q < 4:
            raise ValueError("phase q is 0..3 quarters of a sample")
        C, R = int(clock), int(sig.rate)
        s = sig.starts.astype(object)                       # exact big-int arithmetic
        k = [0] + [-((-(4 * int(x) - q) * C) // (4 * R)) for x in s[1:]]
        self.starts = np.array(k, dtype=np.int64)
        self.values = to_pins(sig.values, len(sig.names))
        self.n = -((-(4 * sig.n - q) * C) // (4 * R))
        self.q, self.clock, self.sig = q, C, sig
        if np.any(np.diff(self.starts) <= 0):
            raise ValueError("two recorded changes fell on one chip clock (rate above the clock)")

    def samples(self):
        return RunSamples(self.starts, self.values, self.n)


class RunSamples:
    """A run list that looks like the receive round's list of per-clock
    values (len, indexing), without holding one int per clock."""

    def __init__(self, starts, values, n):
        self.starts, self.values, self.n = [int(x) for x in starts], [int(x) for x in values], int(n)
        self._i = 0

    def __len__(self):
        return self.n

    def __bool__(self):
        return self.n > 0

    def __getitem__(self, pos):
        if pos < 0:
            pos += self.n
        if not 0 <= pos < self.n:
            raise IndexError(pos)
        i = self._i
        st = self.starts
        if not (st[i] <= pos and (i + 1 == len(st) or pos < st[i + 1])):
            lo, hi = 0, len(st) - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if st[mid] <= pos:
                    lo = mid
                else:
                    hi = mid - 1
            i = lo
        self._i = i
        return self.values[i]

    def __iter__(self):
        for i, s in enumerate(self.starts):
            e = self.starts[i + 1] if i + 1 < len(self.starts) else self.n
            for _ in range(e - s):
                yield self.values[i]


def edge_check(sig, tr):
    """Every recorded edge, per line: same count, and replayed within
    [0, 1) chip clock of its rule time (s - q/4) * C / R."""
    worst, problems = 0.0, []
    for k in range(len(sig.names)):
        rec = sig.edges(k)
        bits = (tr.values >> devices.PIN_BITS[k]) & 1
        rep = tr.starts[1:][np.diff(bits) != 0]
        if len(rec) != len(rep):
            problems.append(f"line {k}: {len(rec)} recorded edges, {len(rep)} replayed")
            continue
        if len(rec):
            exact = (rec.astype(np.float64) - tr.q / 4) * tr.clock / sig.rate
            err = rep - exact
            worst = max(worst, float(err.max()))
            if err.min() < -1e-9 or err.max() >= 1:
                problems.append(f"line {k}: edge error {err.min():.3f}..{err.max():.3f} clocks")
    return {"ok": not problems, "worst_clocks": worst, "problems": problems}


class Observer:
    """A bench monitor: every change of the driven ui_in lines, by clock."""

    def __init__(self, bench, mask):
        self.bench, self.mask, self.changes, self.last, self.n = bench, mask >> 16, [], None, 0

    def step(self, wires):
        v = self.bench.ui_drive & self.mask
        if v != self.last:
            self.changes.append((self.n, v << 16))
            self.last = v
        self.n += 1


def observed_check(obs, tr):
    """The pins the model saw vs the rule: every edge at one constant offset."""
    seen = [(c, v) for c, v in obs.changes]
    want = list(zip(tr.starts.tolist(), tr.values.tolist()))
    # first observed value is the idle value; compare the changes after it
    seen_edges, want_edges = seen[1:], want[1:]
    if [v for _, v in seen_edges] != [v for _, v in want_edges]:
        return {"ok": False, "problem": f"{len(seen_edges)} observed changes vs {len(want_edges)} replayed, "
                                        "or different values"}
    offs = {c - w for (c, _), (w, _) in zip(seen_edges, want_edges)}
    return {"ok": len(offs) <= 1, "offset_clocks": sorted(offs)[:3], "edges": len(seen_edges)}


# ---------------------------------------------------------------- running a hand-in on the model

def limits(device, msgs):
    import rxcommon
    w = sum(math.ceil(devices.payload_bits(device, m) / 8) + 4 for m in msgs)
    return rxcommon.READS_PER_W * w + rxcommon.READS_EXTRA, rxcommon.WRITES_PER_W * w + rxcommon.WRITES_EXTRA


def make_bench(slow=0):
    from pemu.bench import ModelBench

    class SlowBench(ModelBench):
        async def write(self, addr, value):
            for _ in range(slow):
                self._cycle()
            await super().write(addr, value)

        async def read(self, addr, pop=True):
            for _ in range(slow):
                self._cycle()
            return await super().read(addr, pop)
    return SlowBench() if slow else ModelBench()


def run_handin(sig_rx, device, handin, q, truth, slow=0):
    """One judged run: hand-in `handin` on the model, the replay at phase q.
    `truth` is the ground-truth message list (it sets the host limits)."""
    import rxcommon
    g = devices.gap_samples(device, sig_rx.rate)
    sig, cuts = compress_gaps(sig_rx, g)
    tr = TickRuns(sig, q)
    ec = edge_check(sig, tr)
    mask = devices.pin_mask(device)
    A = rxcommon.load(handin, f"handin_{os.getpid()}_{q}")
    b = make_bench(slow)
    obs = b.monitor(Observer(b, mask))
    rl, wl = limits(device, truth)
    t0 = time.time()
    got, rep = asyncio.run(rxcommon.run(b, tr.samples(), mask, A, None, rl, wl, 1000))
    oc = observed_check(obs, tr)
    exact = got == truth
    n = rxcommon.matched(got or [], truth)
    problems = list(rep["problems"])
    if not ec["ok"] or not oc["ok"]:
        problems.append("replay check failed (harness fault, not the hand-in's)")
    return dict(device=device, phase_q=q, verdict="PASS" if exact and not problems else "FAIL",
                exact=exact, matched=n, messages=len(truth), returned=None if got is None else len(got),
                got=got, reads=rep["reads"], read_limit=rl, writes=rep["writes"], write_limit=wl,
                problems=problems, edge_check=ec, observed_check=oc, gaps_cut=len(cuts),
                signal_clocks=tr.n, bench_clocks=b.cycles, slow=slow, wall_s=round(time.time() - t0, 1))


# ---------------------------------------------------------------- the programmers' runner

def read_signal_txt(path, device):
    """SIGNAL.txt in samples at the device's rate: '<sample> <hex>' at every
    change, from sample 0, and a last line at the total length; bit k of the
    value is the receiver's line k (JC(k+1))."""
    d = devices.DEVICES[device]
    ch = []
    for ln in open(path):
        if ln.strip() and not ln.startswith("#"):
            a, v = ln.split()[:2]
            ch.append((int(a), int(v, 16)))
    if len(ch) < 2 or ch[0][0] != 0:
        raise SystemExit("SIGNAL.txt: needs a line for sample 0 and a last line at the total length")
    n = ch[-1][0]
    st = [c for c, _ in ch[:-1]]
    vals = [v for _, v in ch[:-1]]
    keep_s, keep_v = [st[0]], [vals[0]]
    for s, v in zip(st[1:], vals[1:]):
        if v != keep_v[-1]:
            keep_s.append(s)
            keep_v.append(v)
    names = [d["lines"][i] for i in d["rx_lines"]]
    if any(v >> len(names) for v in keep_v):
        raise SystemExit(f"SIGNAL.txt: {device} has {len(names)} line(s); values must fit")
    return srfile.Signal(d["rates"][0], n, names, keep_s, keep_v)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("sr")
    c.add_argument("--device", required=True)
    r = sub.add_parser("run")
    r.add_argument("sr")
    r.add_argument("--device", required=True)
    r.add_argument("--handin", required=True)
    r.add_argument("--phase", default="0")
    r.add_argument("--gt", help="ground truth JSON (groundtruth.py); default: <sr>.truth.json for synthetic")
    r.add_argument("--slow", type=int, default=0)
    r.add_argument("--out")
    t = sub.add_parser("try")
    t.add_argument("signal")
    t.add_argument("msgs")
    t.add_argument("--device", required=True)
    t.add_argument("--handin", required=True)
    t.add_argument("--phase", default="0")
    t.add_argument("--slow", type=int, default=0)
    a = ap.parse_args(argv)
    if a.cmd == "check":
        sig = rx_signal(a.sr, a.device)
        g = devices.gap_samples(a.device, sig.rate)
        cs, cuts = compress_gaps(sig, g)
        print(f"{a.sr}: {sig.n:,} samples at {sig.rate:,} Hz ({sig.n / sig.rate:.3f} s), {len(sig.starts):,} runs, "
              f"lines {sig.names}")
        print(f"gaps over {devices.DEVICES[a.device]['gap_ms']} ms shortened: {len(cuts)}, "
              f"{(sig.n - cs.n) / sig.rate:.3f} s removed; replayed {cs.n / cs.rate:.3f} s")
        ok = True
        for q in devices.PHASES:
            tr = TickRuns(cs, q)
            ec = edge_check(cs, tr)
            ok &= ec["ok"]
            print(f"phase {q}/4: {tr.n:,} chip clocks (model ~{tr.n / MODEL_CLOCKS_PER_S / 60:.0f} min), "
                  f"edge check {'OK' if ec['ok'] else 'FAIL ' + str(ec['problems'][:2])}, "
                  f"worst {ec['worst_clocks']:.2f} clock")
        return 0 if ok else 1
    if a.cmd == "run":
        sig = rx_signal(a.sr, a.device)
        gt_path = a.gt or os.path.splitext(a.sr)[0] + ".truth.json"
        gt = json.load(open(gt_path))
        truth = gt["messages"] if isinstance(gt, dict) else gt
        if isinstance(gt, dict) and not gt.get("valid", True):
            raise SystemExit("the ground truth is not valid: no valid test")
    else:
        sig = read_signal_txt(a.signal, a.device)
        truth = [it["msg"] for it in json.load(open(a.msgs))]
    phases = devices.PHASES if a.phase == "all" else [int(a.phase)]
    reports = [run_handin(sig, a.device, a.handin, q, truth, a.slow) for q in phases]
    for rp in reports:
        print(f"phase {rp['phase_q']}/4: {rp['verdict']} {rp['matched']}/{rp['messages']} "
              f"reads {rp['reads']}/{rp['read_limit']} writes {rp['writes']}/{rp['write_limit']} "
              f"edges {'OK' if rp['edge_check']['ok'] and rp['observed_check']['ok'] else 'FAULT'} "
              f"({rp['signal_clocks']:,} clocks, {rp['wall_s']} s)"
              + (f"  {rp['problems'][:3]}" if rp["problems"] else ""))
    if a.cmd == "run" and a.out:
        json.dump(reports, open(a.out, "w"), indent=1)
    return 0 if all(rp["verdict"] == "PASS" for rp in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
