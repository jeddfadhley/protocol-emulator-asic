"""Baseline for the classifier's data gate: autodetect's RULE-BASED
recogniser ("What is this wire?", pemu.autodetect) on exactly the real
captures, recordings and VAL/TEST split the neural net is scored on.

    python3 -m pemu.nn.rules_baseline SIGROK_DUMPS_DIR [--failures] [--strict] [--fresh]
    (from sw/; --strict: CLKDIV with no wrapped interval, a sensitivity run)

Recordings. Single wires: the same record.pasm words as
evaluate.real_cache() (sigrok_dumps.recordings, CLKDIV "auto", 1,022 runs,
2 windows per wire; checked word for word against them below), handed to
autodetect.classify_words() with the CLKDIV the ranging chose (autodetect
measures absolute time: bauds, NEC's 562.5 us unit, 1-Wire slots).
Two-wire buses: autodetect.classify2() needs both wires on one timeline,
which the net's per-wire words do not keep (word 1 is a constant 6), so the
pair is rebuilt here from the capture's edges: window k = clock edges
k*1023 ... k*1023 + 1022 and the data edges in the same span, one CLKDIV
for both (the clock wire's auto CLKDIV, as the net's clock words), the same 6-tick
pulse loss and 16-bit wrap. The clock wire alone is also scored
(PERIODIC), as the net's "clock" rows are. Windows under F.MIN_RUNS runs
are skipped, as for the net.

Also reported: the chip's own window (one recording = 127 edges on one
wire, 63 per wire on two: the first 127 / 63 of the same windows).

Nothing in autodetect was changed or tuned for this (not on VAL either);
a fitter that raises on a real recording (fit_spi does) is counted and
treated as no fit (_guard, wrapped at run time). Results and the failure
analysis: RULES_BASELINE.md.

Scoring. autodetect's protocol -> family by FAMILY_OF; "unknown" is
UNKNOWN (wrong for a labelled wire, right for a negative). An ambiguous
answer counts as its winner for top-1 accuracy; "answered" = not unknown,
"confident" = not unknown and not ambiguous. Fine labels (autodetect's own
protocol names) from the capture's directory: fine_label(). Wires whose
protocol autodetect does not implement (CAN, USB, SIRC, RC-6, S/PDIF,
Wiegand on one wire, 5/6/9-bit UART) keep their family label and are
also counted separately as rule gaps. Failure tags: failure_tags().
"""

import collections
import os
import re
import sys
import zlib

import numpy as np

from .. import autodetect as A
from . import features as F
from . import sigrok_dumps as S

NMAX = 1022
CHIP_SINGLE, CHIP_PAIR = 127, 63

FAMILY_OF = {
    "UART": "NRZ", "DMX512": "NRZ", "S.BUS": "NRZ", "LIN": "NRZ",
    "PRBS-7": "NRZ", "PRBS-9": "NRZ", "PRBS-15": "NRZ", "PRBS-23": "NRZ", "PRBS-31": "NRZ",
    "NEC IR": "PULSE", "SENT": "PULSE", "IrDA SIR": "PULSE",
    "DShot": "PWMBIT", "WS2812": "PWMBIT",
    "PWM": "PERIODIC", "Servo PWM": "PERIODIC",
    "1-Wire": "ONEWIRE",
    "Manchester": "MANCH", "Manchester (Ethernet-style framing)": "MANCH",
    "I2C": "BUS", "SPI": "BUS", "PS/2": "BUS", "Wiegand": "BUS",
    "unknown": "UNKNOWN",
}
FAMS = ["NRZ", "MANCH", "PULSE", "PWMBIT", "ONEWIRE", "PERIODIC", "BUS"]


def split(relpath):
    """As sw/tests/test_nn.py split(): VAL or TEST by the capture's directory."""
    return "VAL" if zlib.crc32(os.path.dirname(relpath).encode()) % 3 == 0 else "TEST"


def fine_label(kind, rel, probe=""):
    """(autodetect protocol name or None, gap name or ""). None = autodetect
    does not implement this protocol (a rule gap by design)."""
    top = rel.split("/")[0]
    if kind == "pair":
        if top == "i2c":
            return "I2C", ""
        if top == "ps2":
            return "PS/2", ""
        return "SPI", ""                      # spi/, ws2801, lisa_m SPI
    if kind == "clock":
        return "PWM", "clock alone"           # autodetect's nearest: a steady PWM
    if rel.startswith("uart/lin") or re.search(r"(?i)lin-bus", probe):
        return "LIN", ""
    if rel.startswith("uart/toim4243") and re.search(r"(?i)_led$", probe):
        return "IrDA SIR", ""
    m = re.search(r"_(\d)([neo])(\d)", os.path.basename(rel))
    if top == "uart" and m and m.group(1) not in "78":
        return None, f"{m.group(1)}-bit UART"
    if top in ("uart",) or rel.startswith("rfid/em4100/rdm630"):
        return "UART", ""
    return {
        "dmx512": ("DMX512", ""), "can": (None, "CAN"), "usb": (None, "USB low speed"),
        "sent": ("SENT", ""), "wiegand": (None, "Wiegand, one wire"),
        "dali": ("Manchester", ""), "spdif": (None, "S/PDIF biphase-mark"),
        "onewire": ("1-Wire", ""), "pwm": ("PWM", ""),
    }.get(top) or (
        ("NEC IR", "") if "nec" in rel else
        (None, "Sony SIRC") if rel.startswith("ir/sirc") else
        ("Manchester", "") if rel.startswith("ir/rc-5") else
        (None, "RC-6") if rel.startswith("ir/rc-6") else
        ("WS2812", "") if rel.startswith("led/ws281") else
        ("PWM", "") if rel.startswith("led/5050") else (None, "?"))


def fine_ok(pred, fine):
    if fine is None:
        return False
    if fine == "PWM":
        return pred in ("PWM", "Servo PWM")
    if fine == "Manchester":
        return pred.startswith("Manchester")
    return pred == fine


# ----- recordings -----

# CLKDIV ranging: 32 = sigrok_dumps.recordings()'s "auto" (1 interval in 32
# may wrap: the net's recordings); 0 = no interval may wrap (--strict, a
# sensitivity run: autodetect measures absolute time, the net does not)
WRAP_ALLOW = 32


def _auto_div(samples, rate, nmax=NMAX):
    """sigrok_dumps.recordings()'s CLKDIV ranging, returning the CLKDIV."""
    clocks = np.round(np.asarray(samples[:nmax + 2], dtype=np.float64) * S.CLK_HZ / rate)
    d = np.diff(clocks)
    lim = len(d) // WRAP_ALLOW if WRAP_ALLOW else 0
    return next((v for v in [0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023]
                 if np.sum(d / (v + 1) > 65535) <= lim), 1023)


def _keep(times, min_gap=S.MIN_GAP):
    """record()'s pulse loss: a pulse shorter than min_gap ticks loses both edges."""
    kept = []
    for x in times:
        if kept and x - kept[-1] < min_gap:
            kept.pop()
            continue
        kept.append(x)
    return kept


def _wraps(sample_gaps, rate, div):
    """Intervals in the window that wrapped at 65,536 ticks."""
    return int(np.sum(np.asarray(sample_gaps) * S.CLK_HZ / rate / (div + 1) > 65535))


def _rec(level_before, times, origin, div, max_edges=None):
    """An autodetect Recording of edges at `times` (ticks) after `origin`."""
    kept = _keep(times)
    if max_edges:
        kept = kept[:max_edges]
    if not kept:
        return None
    iv = [(kept[0] - origin) & 0xFFFF] + [(b - a) & 0xFFFF for a, b in zip(kept, kept[1:])]
    return A.Recording(level_before, iv, div)


def load(root, entry, nmax=NMAX, windows=S.WINDOWS):
    """Rows for one catalogue entry: dicts with kind, family, rel, chan,
    window, rate, div, runs, p10 (10th-percentile run in capture samples),
    and `words` (single) or `pair` = (clock Recording, data Recording) on
    one timeline."""
    kind, fam, rel, chans = entry
    path = os.path.join(root, rel)
    rate, _, probes, _ = S.read_meta(path)
    rate, ed = S.edges(path, list(chans), max_edges=windows * (nmax + 2) + 8)
    if not rate:
        raise ValueError("no samplerate")          # as sigrok_dumps.recordings()
    out = []
    if kind != "pair":
        for c in chans:
            lvl0, samples = ed[c]
            if lvl0 is None or len(samples) < 3:
                continue
            div = _auto_div(samples, rate, nmax)
            ticks = S.to_ticks(samples, rate, div).tolist()
            pos = 0
            for k in range(windows):
                seg = ticks[pos:pos + nmax + 1]
                if len(seg) < 3:
                    break
                w = S.record(lvl0 ^ (pos & 1), seg, max_runs=nmax)
                if w is None:
                    break
                sm = np.diff(samples[pos:pos + nmax + 1])
                out.append(dict(kind=kind, family=fam, rel=rel, chan=c, window=k, rate=rate,
                                div=div, words=w, runs=len(w) - 2,
                                p10=float(np.percentile(sm, 10)) if len(sm) else 0.0,
                                wraps=_wraps(sm, rate, div), lv0=(1 - (w[0] & 1),),
                                probe=probes.get(c, "")))
                pos += nmax + 1
        return out
    cc, dc = chans
    (l0c, sc), (l0d, sd) = ed[cc], ed[dc]
    if l0c is None or len(sc) < 3:
        return out
    div = _auto_div(sc, rate, nmax)          # the clock wire's (as the net's clock words)
    tc = S.to_ticks(sc, rate, div).tolist()
    td = S.to_ticks(sd, rate, div).tolist() if sd else []
    pos = 0
    for k in range(windows):
        seg = tc[pos:pos + nmax + 1]
        if len(seg) < 3:
            break
        t0, t1 = seg[0], seg[-1]
        i0 = int(np.searchsorted(td, t0))
        i1 = int(np.searchsorted(td, t1, side="right"))
        origin = t0 - 6
        rc = _rec(l0c ^ (pos & 1), seg, origin, div)
        if rc is None or len(rc) < 3:          # every clock pulse under 6 ticks: nothing
            break                              # recorded (the net's words are None too)
        dseg = td[i0:i1]
        rd = _rec(l0d ^ (i0 & 1), dseg, origin, div) if dseg else \
            A.Recording(l0d ^ (i0 & 1), [], div, end=rc.end)
        rd.end = rc.end = max(rc.end, rd.end)
        # the chip's window: 63 edges per wire, on the same timeline
        rc63 = _rec(l0c ^ (pos & 1), seg, origin, div, CHIP_PAIR)
        cut = (t0 + int(sum(rc63.intervals) - 6)) if rc63 else t1
        d63 = [x for x in dseg if x <= cut][:CHIP_PAIR]
        rd63 = _rec(l0d ^ (i0 & 1), d63, origin, div) if d63 else \
            A.Recording(l0d ^ (i0 & 1), [], div, end=rc63.end)
        sm = np.diff(sc[pos:pos + nmax + 1])
        out.append(dict(kind="pair", family="BUS", rel=rel, chan=chans, window=k, rate=rate,
                        div=div, pair=(rc, rd), pair63=(rc63, rd63), runs=len(rc) - 1,
                        p10=float(np.percentile(sm, 10)) if len(sm) else 0.0,
                        wraps=_wraps(sm, rate, div) + _wraps(np.diff(sd[i0:i1]), rate, div),
                        lv0=(rc.level0, rd.level0), probe=""))
        pos += nmax + 1
    return out


# ----- classification -----

CRASHES = collections.Counter()


def _guard(f):
    """A fitter that raises on a real recording is counted and treated as
    'does not fit' (autodetect itself is not edited)."""
    def g(*a):
        try:
            return f(*a)
        except Exception as e:
            CRASHES[f"{f.__name__}: {type(e).__name__}: {e}"] += 1
            return None
    g.__name__ = f.__name__
    return g


def _install_guards():
    if getattr(A, "_rules_baseline_guarded", False):
        return
    A.FITTERS[:] = [_guard(f) for f in A.FITTERS]
    for n in ("fit_i2c", "fit_spi", "fit_ps2", "fit_wiegand"):
        setattr(A, n, _guard(getattr(A, n)))
    A._rules_baseline_guarded = True

def _constant(rec):
    """True when one line level never lasts under 1.6 bit times (on the
    recording's own grid): the data is (nearly) one repeated value, which
    fit_serial deliberately discounts by half."""
    runs = rec.runs()
    T = A.grid_T([L for _, _, L in runs], rec.tick)[0] if len(runs) >= 8 else None
    if not T:
        return False
    sh = {0: [], 1: []}
    for lvl, _, L in runs:
        sh[lvl].append(L)
    return any(v and min(v) > 1.6 * T for v in sh.values())


def _det(d):
    return dict(pred=d.protocol, score=round(d.score, 3), amb=bool(d.ambiguous),
                alts=d.alternatives[:3], notes=d.notes[:3], params=d.params)


def trim_to_idle(rec, idle, k_long=3.0):
    """Diagnostic only (not part of the baseline): the recording from the
    end of its first long run at the idle level, so that it starts idle as
    most fitters require. None if there is no such run."""
    runs = rec.runs()
    if not runs:
        return None
    med = A._median([L for _, _, L in runs])
    for k, (lvl, _, L) in enumerate(runs):
        if lvl == idle and L >= k_long * med:
            t = rec.times[k + 1:]
            iv = [6] + [(b - a) / rec.tick for a, b in zip(t, t[1:])]
            return A.Recording(idle, iv, rec.clkdiv) if len(t) > 12 else None
    return None


def trim_pair(rc, rd, k_long=4.0):
    """Diagnostic: both wires from the middle of the first clock-high run
    of k_long median runs or more at which the data is also high (a bus
    idle between transactions)."""
    runs = rc.runs()
    if not runs:
        return None
    med = A._median([L for _, _, L in runs])
    for k, (lvl, t0, L) in enumerate(runs):
        if lvl == 1 and L >= k_long * med and rd.level_at(t0 + L // 2) == 1:
            cut = t0 + L // 2
            out = []
            for r in (rc, rd):
                t = [x for x in r.times if x > cut]
                if not t:
                    return None
                iv = [(t[0] - cut) / r.tick] + [(b - a) / r.tick for a, b in zip(t, t[1:])]
                out.append(A.Recording(1, iv, r.clkdiv))
            return out
    return None


IDLE = {"NEC IR": 1, "SENT": 1, "IrDA SIR": 1, "1-Wire": 1, "WS2812": 0}


def classify_row(r):
    """Adds pred/score/amb/... (the 1,022-run window) and chip_pred (the
    chip's 127 / 63-edge window). Pairs also yield a 'clock' row."""
    out = []
    if r["kind"] == "pair":
        rc, rd = r["pair"]
        if r["runs"] < F.MIN_RUNS:
            return out
        x = dict(r, **_det(A.classify2(rc, rd)))
        x["chip_pred"] = A.classify2(*r["pair63"]).protocol
        tp = trim_pair(rc, rd)
        x["trim_pred"] = A.classify2(*tp).protocol if tp else None
        out.append(x)
        clk = A.Recording(rc.level0, rc.intervals, rc.clkdiv)
        y = dict(r, kind="clock", family="PERIODIC", **_det(A.classify(clk)))
        y["chip_pred"] = A.classify(A.Recording(rc.level0, rc.intervals[:CHIP_SINGLE + 1],
                                                rc.clkdiv)).protocol
        y.pop("pair", None), y.pop("pair63", None)
        out.append(y)
        x.pop("pair", None), x.pop("pair63", None)
        return out
    w = r["words"]
    if len(w) - 2 < F.MIN_RUNS:
        return out
    x = dict(r, **_det(A.classify_words(w, r["div"])))
    x["chip_pred"] = A.classify_words(w[:2 + CHIP_SINGLE], r["div"]).protocol
    fine = fine_label(r["kind"], r["rel"], r.get("probe", ""))[0]
    rec = A.Recording.from_words(w, r["div"])
    tr = trim_to_idle(rec, IDLE[fine]) if fine in IDLE and rec.level0 != IDLE[fine] else None
    x["trim_pred"] = A.classify(tr).protocol if tr else None
    x["const"] = _constant(rec)
    out.append(x)
    return out


def _work(args):
    global WRAP_ALLOW
    root, entry, WRAP_ALLOW = args
    _install_guards()
    CRASHES.clear()
    try:
        rows = load(root, entry)
    except Exception as e:                      # unreadable capture (as real_cache skips)
        return [dict(kind="error", rel=entry[2], err=str(e))]
    out = [y for r in rows for y in classify_row(r)]
    if CRASHES:
        out.append(dict(kind="crash", rel=entry[2], crashes=dict(CRASHES)))
    return out


def run(root, workers=8):
    from concurrent.futures import ProcessPoolExecutor
    cat = S.catalogue(root)
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_work, [(root, e, WRAP_ALLOW) for e in cat], chunksize=2))
    rows = [y for rs in res for y in rs]
    for y in rows:
        if y["kind"] in ("error", "crash"):
            continue
        y["split"] = split(y["rel"])
        y["fine"], y["gap"] = fine_label(y["kind"], y["rel"], y.get("probe", ""))
        y["pfam"] = FAMILY_OF.get(y["pred"], "OTHER")
        y["chip_pfam"] = FAMILY_OF.get(y["chip_pred"], "OTHER")
        y["ok"] = y["pfam"] == y["family"]
        y["tags"] = failure_tags(y)
    return rows


# ----- failure analysis -----

# fewest runs that hold one checkable frame (or a burst for the generic
# fitters): below this a window cannot be identified by any rule
MIN_EVIDENCE = {"UART": 20, "LIN": 40, "DMX512": 40, "IrDA SIR": 20, "NEC IR": 67, "SENT": 20,
                "WS2812": 48, "1-Wire": 24, "PWM": 12, "Manchester": 24, "I2C": 40, "SPI": 32,
                "PS/2": 22}


def failure_tags(y):
    """Automatic, first-match tags for a wrong scored row (checked by hand
    for the report): 'gap: X' = autodetect has no rule for X; 'short' = the
    window holds less than one checkable frame; 'undersampled' = the
    capture's sample period is more than 1/4 of the signal's 10th-percentile
    run (the fitters' grid tolerances are 0.08-0.3 of a unit, so +-1 sample
    of quantisation alone breaks them); 'carrier' = an IR capture of the
    modulated LED drive (runs under 40 us), not a receiver's output;
    'start' = the window starts away from the idle level the fitter
    requires (mid-frame, or a capture triggered on the first falling edge);
    'wrap' = CLKDIV ranging (which allows 1 in 32) left intervals over
    65,535 ticks inside the window (on a pair this also shifts one wire's
    timeline against the other's); 'constant' = serial data
    that is one repeated value (a periodic wave: fit_serial halves its
    score on purpose); 'rule' = none of these:
    the protocol is supported, sampled well enough and long enough, and the
    fitter still did not accept it."""
    if y["kind"] in ("negative", "other") or y.get("ok"):
        return []
    if y["fine"] is None or y["kind"] == "clock":
        return ["gap: " + y["gap"]]
    if y["runs"] < MIN_EVIDENCE.get(y["fine"], 20):
        return ["short"]
    if y["p10"] and y["p10"] < 4:
        return ["undersampled"]
    if y["fine"] in ("NEC IR", "Manchester") and y["rel"].startswith("ir/") and \
            y["p10"] / y["rate"] < 40e-6:
        return ["carrier"]
    if (y["fine"] in IDLE and y["lv0"][0] != IDLE[y["fine"]]) or \
            (y["fine"] in ("I2C", "PS/2") and y["lv0"] != (1, 1)):
        return ["start"]
    if y["wraps"]:
        return ["wrap"]
    if y["fine"] in ("UART", "DMX512", "LIN") and y.get("const"):
        return ["constant"]
    return ["rule"]


# ----- report -----

def _acc(sel, key="ok"):
    return (float(np.mean([r[key] for r in sel])), len(sel)) if sel else (float("nan"), 0)


def summary(rows, part, clocks=True):
    sc = [r for r in rows if r.get("split") == part and r["kind"] in ("single", "pair")
          + (("clock",) if clocks else ())]
    neg = [r for r in rows if r.get("split") == part and r["kind"] == "negative"]
    per = {f: _acc([r for r in sc if r["family"] == f]) for f in FAMS}
    ans = [r for r in sc if r["pred"] != "unknown"]
    conf = [r for r in ans if not r["amb"]]
    fine = [r for r in sc if r["fine"] is not None and r["kind"] != "clock"]
    return dict(
        n=len(sc), acc=_acc(sc)[0], per=per,
        macro=float(np.nanmean([a for a, n in per.values() if n])),
        coverage=len(ans) / max(1, len(sc)), acc_answered=_acc(ans)[0],
        coverage_conf=len(conf) / max(1, len(sc)), acc_conf=_acc(conf)[0],
        chip=float(np.mean([r["chip_pfam"] == r["family"] for r in sc])) if sc else 0,
        neg_n=len(neg), neg_unknown=float(np.mean([r["pred"] == "unknown" for r in neg])) if neg else 0,
        neg_unk_amb=float(np.mean([r["pred"] == "unknown" or r["amb"] for r in neg])) if neg else 0,
        fine_n=len(fine), fine=float(np.mean([fine_ok(r["pred"], r["fine"]) for r in fine])) if fine else 0,
        gaps=len([r for r in sc if r["fine"] is None]))


def nn_summary(root, rows=None):
    """The net's numbers on the same captures (evaluate.real +
    summarise_real); with `rows`, also sets each scored row's nn_pred (the
    net's family for the same window: rows are matched by kind, capture,
    channels and window order)."""
    from . import evaluate as E
    from .model import IntMLP
    net = IntMLP.load()
    nrows = E.real(net, E.real_cache(root, "auto"))
    out = {}
    for part in ("VAL", "TEST"):
        out[part] = E.summarise_real([x for x in nrows if split(x[2]) == part], net.classes, 16)
    if rows is not None:
        by = collections.defaultdict(list)
        for x in nrows:
            by[(x[0], x[2], tuple(x[3]))].append(x[5])
        mine = collections.defaultdict(list)
        for r in rows:
            if r["kind"] in ("single", "pair", "clock", "negative", "other"):
                ch = tuple(r["chan"]) if isinstance(r["chan"], tuple) else (r["chan"],)
                mine[(r["kind"], r["rel"], ch[:1] if r["kind"] == "clock" else ch)].append(r)
        for k, rs in mine.items():
            preds = by.get(k, [])
            for r, p in zip(sorted(rs, key=lambda r: r["window"]), preds):
                r["nn_pred"] = p
    return out


def in_scope(r):
    """A window autodetect claims to handle and that the capture serves:
    a protocol it implements (not a clock alone), at least one checkable
    frame, at least 4 samples per short run, not an IR carrier."""
    return (r["kind"] in ("single", "pair") and r["fine"] is not None
            and r["runs"] >= MIN_EVIDENCE.get(r["fine"], 20) and r["p10"] >= 4
            and not (r["fine"] in ("NEC IR", "Manchester") and r["rel"].startswith("ir/")
                     and r["p10"] / r["rate"] < 40e-6))


def report(rows, nn=None):
    L = []
    errs = [r for r in rows if r["kind"] == "error"]
    if errs:
        L.append(f"unreadable captures skipped: {len(errs)}")
    cr = collections.Counter()
    for r in rows:
        if r["kind"] == "crash":
            for k, v in r["crashes"].items():
                cr[k + f" ({r['rel']})"] += v
    if cr:
        L.append("fitter exceptions on real data (treated as no fit):")
        L += [f"  {v}x {k}" for k, v in cr.most_common()]
    for part in ("VAL", "TEST"):
        s, s1 = summary(rows, part), summary(rows, part, clocks=False)
        L.append(f"\n== {part} ==  scored windows {s['n']} (of which clock-alone "
                 f"{s['n'] - s1['n']}); rule-gap windows {s['gaps']}")
        L.append(f"{'family':9s}{'n':>5s}{'rules':>8s}" + (f"{'net':>8s}" if nn else ""))
        for f in FAMS:
            a, n = s["per"][f]
            nnv = nn[part]["per"].get(f, (float("nan"), 0))[0] if nn else None
            L.append(f"{f:9s}{n:5d}{a:8.3f}" + (f"{nnv:8.3f}" if nn else ""))
        L.append(f"{'overall':9s}{s['n']:5d}{s['acc']:8.3f}" + (f"{nn[part]['acc']:8.3f}" if nn else "")
                 + (f"  (net n={nn[part]['n']})" if nn else ""))
        L.append(f"{'macro':9s}{'':5s}{s['macro']:8.3f}" + (f"{nn[part]['macro']:8.3f}" if nn else ""))
        L.append(f"without clock-alone rows: {s1['acc']:.3f} (n={s1['n']})")
        L.append(f"answered (not unknown): coverage {s['coverage']:.3f}, accuracy when answering "
                 f"{s['acc_answered']:.3f}")
        L.append(f"confident (not unknown, not ambiguous): coverage {s['coverage_conf']:.3f}, "
                 f"accuracy {s['acc_conf']:.3f}")
        L.append(f"chip window (127 edges / 63 per wire): {s['chip']:.3f}")
        ins = [r for r in rows if r.get("split") == part and in_scope(r)]
        if ins:
            nnok = [r.get("nn_pred") == r["family"] for r in ins if "nn_pred" in r]
            L.append(f"in scope (supported protocol, >= 1 frame, >= 4 samples/run, no IR carrier): "
                     f"n={len(ins)}, rules {np.mean([r['ok'] for r in ins]):.3f}, "
                     f"fine {np.mean([fine_ok(r['pred'], r['fine']) for r in ins]):.3f}"
                     + (f", net {np.mean(nnok):.3f} (n={len(nnok)})" if nnok else ""))
        sc_ = [r for r in rows if r.get("split") == part and r["kind"] in ("single", "pair", "clock")
               and "nn_pred" in r]
        if sc_:
            both = collections.Counter((r["ok"], r["nn_pred"] == r["family"]) for r in sc_)
            L.append(f"rules vs net, same windows (n={len(sc_)}): both right {both[(True, True)]}, "
                     f"rules only {both[(True, False)]}, net only {both[(False, True)]}, "
                     f"neither {both[(False, False)]}")
            ag = [r for r in sc_ if r["pred"] != "unknown" and r["pfam"] == r["nn_pred"]]
            if ag:
                L.append(f"rules answer and agree with the net: coverage {len(ag) / len(sc_):.3f}, "
                         f"accuracy {np.mean([r['ok'] for r in ag]):.3f}")
        an1 = [r for r in rows if r.get("split") == part and r["kind"] in ("single", "pair")
               and r["pred"] != "unknown"]
        if an1:
            L.append(f"answered, no clock-alone rows: n={len(an1)}, accuracy "
                     f"{np.mean([r['ok'] for r in an1]):.3f}")
        L.append(f"fine protocol (autodetect's own names, supported protocols, no clock rows): "
                 f"{s['fine']:.3f} (n={s['fine_n']})")
        L.append(f"negatives: unknown {s['neg_unknown']:.3f}, unknown or ambiguous "
                 f"{s['neg_unk_amb']:.3f} (n={s['neg_n']})" +
                 (f"; net {nn[part]['neg_ok']:.3f}" if nn else ""))
        sc = [r for r in rows if r.get("split") == part and r["kind"] in ("single", "pair", "clock")]
        conf = collections.defaultdict(collections.Counter)
        for r in sc:
            conf[r["family"]][r["pfam"]] += 1
        cols = FAMS + ["UNKNOWN"]
        L.append("confusion (true \\ rules):  " + " ".join(f"{c[:7]:>7s}" for c in cols))
        for f in FAMS:
            L.append(f"  {f:9s}{'':16s}" + " ".join(f"{conf[f][c]:7d}" for c in cols))
        fails = [r for r in sc if not r["ok"]]
        tags = collections.Counter(r["tags"][0].split(":")[0] for r in fails)
        L.append(f"failures {len(fails)}: " + ", ".join(f"{k} {v}" for k, v in tags.most_common()))
        tf = collections.defaultdict(collections.Counter)
        for r in fails:
            tf[r["tags"][0].split(":")[0]][r["family"]] += 1
        for k, c in sorted(tf.items()):
            L.append(f"  {k:13s}" + ", ".join(f"{f} {v}" for f, v in c.most_common()))
        st = [r for r in fails if r["tags"][0] == "start"]
        rec_ = sum(1 for r in st if r.get("trim_pred") and fine_ok(r["trim_pred"], r["fine"]))
        L.append(f"  what-if (diagnostic, not the baseline): 'start' failures right when the "
                 f"recording is trimmed to begin idle: {rec_}/{len(st)}")
        byfine = collections.defaultdict(lambda: [0, 0])
        for r in sc:
            if r["kind"] != "clock":
                k = r["fine"] or ("gap: " + r["gap"])
                byfine[k][0] += fine_ok(r["pred"], r["fine"])
                byfine[k][1] += 1
        L.append("fine: " + ", ".join(f"{k} {a}/{n}" for k, (a, n) in sorted(byfine.items())))
    oth = collections.defaultdict(collections.Counter)
    for r in rows:
        if r["kind"] in ("other", "negative"):
            oth[r["family"] if r["kind"] == "other" else "NEG"][r["pred"] + ("?" if r["amb"] else "")] += 1
    L.append("\nother protocols / negatives (? = ambiguous):")
    for k, c in sorted(oth.items()):
        L.append(f"  {k}: {dict(c.most_common(5))}")
    return "\n".join(L)


def failures(rows, part=None):
    out = []
    for r in rows:
        if r["kind"] in ("single", "pair", "clock") and not r["ok"] and (part is None or r["split"] == part):
            out.append(f"{r['split']:4s} {r['tags'][0]:22s} {r['family']:8s} {r['fine'] or '-':10s} "
                       f"-> {r['pred']}{'?' if r['amb'] else ''} {r['score']:.2f}  runs {r['runs']:4d} "
                       f"p10 {r['p10']:7.1f}smp rate {r['rate']:.0e} div {r['div']}  "
                       f"{r['rel']}:{r['chan']}#{r['window']}  alts {r['alts']}")
    return "\n".join(out)


def check_same_words(root, rows):
    """The single-wire words are evaluate.real_cache()'s, word for word."""
    from . import evaluate as E
    cache = {(e[2], c): ws for e in E.real_cache(root, "auto") for c, ws in e[5].items()}
    bad = [r for r in rows if r["kind"] in ("single", "negative", "other")
           and cache.get((r["rel"], r["chan"]), [None] * 9)[r["window"]] != r["words"]]
    return len(bad)


if __name__ == "__main__":
    import pickle
    root = sys.argv[1]
    from .train import CACHE
    strict = "--strict" in sys.argv
    if strict:
        WRAP_ALLOW = 0
    path = os.path.join(CACHE, "rules_baseline" + ("_strict" if strict else "") + ".pkl")
    if os.path.exists(path) and "--fresh" not in sys.argv:
        rows = pickle.load(open(path, "rb"))
    else:
        rows = run(root)
        os.makedirs(CACHE, exist_ok=True)
        pickle.dump(rows, open(path, "wb"))
    print(f"single-wire windows differing from the net's: {check_same_words(root, rows)}"
          + (" (expected: --strict ranges CLKDIV differently)" if strict else ""))
    print(report(rows, nn_summary(root, rows)))
    if "--failures" in sys.argv:
        print("\nfailures:\n" + failures(rows))
