"""What is this wire? Randomized checks of protocol autodetect.

For every protocol, random signals (random bit times, framings, polarities,
units, ticks, data) come from the device models in sw/pemu/more/autodetect.py.
Each trial must be named correctly, with parameters within tolerance, and
the data decoded exactly. Negative control: random edges must come out as
"unknown".

  test_confusion_ideal   many trials per protocol, classifier only, on the
                         recording record.pasm would make (fast)
  test_chip_end_to_end   fewer trials, everything on the chip model:
                         record -> classify -> auto-load decoder -> decode live
  test_ideal_is_chip     the fast path's recordings equal the chip's
  test_vcd_*             VCD export round-trips; sigrok's own decoders,
                         timed with the *detected* parameters, read it back

Run with -s for the confusion tables. A bigger study (also end to end):
    python3 tests/test_autodetect.py 100
"""

import asyncio
import collections
import os
import random
import sys

import pytest

from pemu import autodetect as ad
from pemu.bench import ModelBench
from pemu.more import autodetect as m

N_IDEAL = 40          # per protocol, classifier only
N_CHIP = 5            # per protocol, end to end on the chip model
SEED_IDEAL = 100_000
SEED_CHIP = 200_000


def _classify(trial, recs):
    return ad.classify2(*recs) if trial.two_wire else ad.classify(recs[0])


def run_ideal(name, seed):
    trial = m.GENERATORS[name](random.Random(seed))
    det = _classify(trial, m.ideal_recordings(trial))
    return trial, det, m.check(trial, det, live=False)


def run_chip(name, seed, clkdiv=0):
    trial = m.GENERATORS[name](random.Random(seed))
    det = asyncio.run(m.run_trial(ModelBench(), trial, clkdiv))
    return trial, det, m.check(trial, det, live=True)


def study(runner, n, seed0):
    """{protocol: Counter} and failure examples."""
    rows, fails = {}, []
    for name in m.GENERATORS:
        c = collections.Counter()
        for k in range(n):
            trial, det, problems = runner(name, seed0 + 1000 * len(rows) + k)
            c["trials"] += 1
            c["named " + det.protocol] += 1
            if not problems:
                c["right"] += 1
                c["ambiguous"] += det.ambiguous
            else:
                fails.append((name, seed0 + 1000 * len(rows) + k, problems[:2]))
        rows[name] = c
    return rows, fails


def table(rows):
    names = sorted({k[6:] for c in rows.values() for k in c if k.startswith("named ")})
    lines = ["%-11s %6s %6s %5s  named as" % ("signal", "trials", "right", "amb.")]
    for name, c in rows.items():
        named = ", ".join(f"{p}: {c['named ' + p]}" for p in names if c["named " + p])
        lines.append("%-11s %6d %6d %5d  %s" % (name, c["trials"], c["right"], c["ambiguous"], named))
    return "\n".join(lines)


def test_confusion_ideal():
    rows, fails = study(run_ideal, N_IDEAL, SEED_IDEAL)
    print("\nclassifier only, %d random signals per protocol:\n" % N_IDEAL + table(rows))
    assert not fails, fails[:5]


def test_chip_end_to_end():
    rows, fails = study(run_chip, N_CHIP, SEED_CHIP)
    print("\nend to end on the chip model, %d per protocol:\n" % N_CHIP + table(rows))
    assert not fails, fails[:5]


@pytest.mark.parametrize("name", [n for n in m.GENERATORS if n != "noise"])
def test_ideal_is_chip(name):
    """The fast path models record.pasm exactly: every interval after the
    first (which depends on when the host started the recorder) is the
    chip's own, to the clock."""
    seed = 300_000 + len(name)
    ideal = m.ideal_recordings(m.GENERATORS[name](random.Random(seed)))
    trial = m.GENERATORS[name](random.Random(seed))
    b = ModelBench()
    slots = m._slots(b)
    m._load(slots, trial.phases[0])
    most = 63 if trial.two_wire else 127

    async def wait():
        for s in slots:
            s.open = True
        await b.run_until(lambda: trial.phases[0].done() or max(s.edges for s in slots[:2]) >= most)
        for s in slots:
            s.open = False

    pins = (ad.SIG_IN, ad.SIG_IN2) if trial.two_wire else (ad.SIG_IN,)
    chip = asyncio.run(ad.capture(b, wait, 0, pins))
    if trial.two_wire:       # the two timelines: both start on the same clock
        off = [c.intervals[0] - i.intervals[0] for c, i in zip(chip, ideal)]
        assert off[0] == off[1], off
    for c, i in zip(chip, ideal):
        assert c.level0 == i.level0
        n = min(len(c.intervals), len(i.intervals))
        assert n >= 40 or n == len(i.intervals), (len(c.intervals), len(i.intervals))
        assert c.intervals[1:n] == i.intervals[1:n]


@pytest.mark.parametrize("name", ["nec", "dmx", "uart"])
def test_coarser_tick(name):
    """CLKDIV 1 (2 clocks per tick): half the time resolution, twice the
    longest gap. Still named, measured and decoded."""
    for k in range(3):
        _, det, problems = run_chip(name, 400_000 + k, clkdiv=1)
        assert not problems, problems


# ----- VCD export -----

def _chip_trial(name, seed):
    trial = m.GENERATORS[name](random.Random(seed))
    det = asyncio.run(m.run_trial(ModelBench(), trial))
    assert not m.check(trial, det), m.check(trial, det)
    return trial, det


def _samples(vcd_sig, ts_ps, clk_hz, nbits):
    """Per-clock samples (bit k = signal k) from from_vcd() output."""
    period_ps = 1e12 / clk_hz
    ev = sorted((round(t * ts_ps / period_ps), k, v)
                for k, (_, changes) in enumerate(vcd_sig) for t, v in changes)
    level = [init for init, _ in vcd_sig]
    end = ev[-1][0] + 400
    out, j = [], 0
    for t in range(end):
        while j < len(ev) and ev[j][0] <= t:
            level[ev[j][1]] = ev[j][2]
            j += 1
        out.append(sum(v << k for k, v in enumerate(level)))
    return out


def test_vcd_roundtrip(tmp_path):
    _, det = _chip_trial("i2c", 5)
    path = tmp_path / "i2c.vcd"
    text = ad.to_vcd(det.recordings, str(path))
    assert path.read_text() == text
    sig, ts = ad.from_vcd(text)
    assert list(sig) == [r.name for r in det.recordings]
    scale = 1e12 / det.recordings[0].clk_hz / ts
    for r, (init, changes) in zip(det.recordings, sig.values()):
        assert init == r.level0
        assert [t for t, _ in changes] == [round(x * scale) for x in r.times]
        assert [v for _, v in changes] == [r.after(i) for i in range(len(r))]


def _sigrok():
    from pemu import sigrok
    d = os.path.join(os.path.abspath(sigrok.CACHE), "decoders")
    if not os.path.isdir(d):
        pytest.skip("sigrok decoders not cloned (see pemu/sigrok.py)")
    return sigrok


@pytest.mark.parametrize("seed", [11, 12, 13])
def test_vcd_sigrok_uart(seed):
    """A UART recording, exported as VCD and read back, decoded by sigrok's
    own UART decoder at the baud rate PEMU *detected*: the same bytes."""
    sigrok = _sigrok()
    trial, det = _chip_trial("uart", seed)
    q = det.params
    sig, ts = ad.from_vcd(ad.to_vcd(det.recordings))
    tr = _samples(list(sig.values()), ts, ad.CLK_HZ, 1)
    opts = {"baudrate": ad.CLK_HZ / q["bit_clocks"],
            "parity": {"N": "none", "E": "even", "O": "odd"}[q["parity"]],
            "invert_rx": "yes" if q["inverted"] else "no"}
    r = sigrok.decode("uart", tr, {"rx": 0}, ad.CLK_HZ, opts)
    got = [int(x, 16) for x in sigrok.texts(r, "rx-data")]
    # sigrok may also "decode" the frame the recording window cut short
    # (from the held level); autodetect leaves that one out
    assert got[:len(det.data)] == det.data and len(got) - len(det.data) <= 1, (got, det.data)


def test_vcd_sigrok_i2c_and_nec():
    sigrok = _sigrok()
    _, det = _chip_trial("i2c", 7)
    sig, ts = ad.from_vcd(ad.to_vcd(det.recordings))
    tr = _samples(list(sig.values()), ts, ad.CLK_HZ, 2)
    scl = 0 if det.params["scl"] == "a" else 1
    r = sigrok.decode("i2c", tr, {"scl": scl, "sda": 1 - scl}, ad.CLK_HZ)
    data = [d[1][0] for *_, kind, d in r if kind == "ann" and d[0] in ("data-write", "data-read")]
    addr, rw, payload, _ = det.data[0]
    assert data == ["Data %s: %02X" % (rw, v) for v in payload], data

    _, det = _chip_trial("nec", 7)
    sig, ts = ad.from_vcd(ad.to_vcd(det.recordings))
    tr = _samples(list(sig.values()), ts, ad.CLK_HZ, 1)
    rate = det.params["unit_clocks"] / 562.5e-6         # the *detected* unit = 562.5 us
    r = sigrok.decode("ir_nec", tr, {"ir": 0}, rate, {"polarity": "active-low"})
    got = [d[1][0] for *_, kind, d in r if kind == "ann" and d[0] in ("addr", "cmd", "repeat-code")]
    want = []
    for item in det.data:
        want += ["Repeat code"] if item[0] == "repeat" else \
            ["Address: 0x%02X" % item[1], "Command: 0x%02X" % item[2]]
    assert got == want, (got, want)


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    rows, fails = study(run_ideal, n, 500_000)
    print("classifier only, %d random signals per protocol:\n" % n + table(rows))
    for f in fails[:10]:
        print("  FAIL", str(f)[:300])
    rows, fails = study(run_chip, n, 600_000)
    print("\nend to end on the chip model (record, classify, auto-load, decode live), "
          "%d per protocol:\n" % n + table(rows))
    for f in fails[:10]:
        print("  FAIL", str(f)[:300])
