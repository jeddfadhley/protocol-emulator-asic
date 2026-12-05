"""What is this wire? Randomized checks of protocol autodetect.

Signals come from sw/pemu/more/autodetect.py: GENERATORS (supported
protocols with random parameters and data), the same with `impair()`
(per-edge jitter and a glitch), and NEGATIVES (signals it does not claim
to support, or supports only generically; the right answer is given with
each, usually "unknown"). A trial is right when the protocol is named
correctly, its parameters are within tolerance and the data is decoded
(exactly when clean; see `check()` for impaired trials).

  test_*_ideal         classifier only, on the recording record.pasm would
                       make (computed from the device models: fast)
  test_impaired_chip   a few impaired trials end to end on the chip model
  test_ideal_is_chip   the fast path's recordings equal the chip's
  test_vcd_*           VCD export round-trips; sigrok's own decoders,
                       timed with the *detected* parameters, read it back
The clean end-to-end runs (record -> classify -> auto-load the decoder ->
decode live) are the autodetect SCENARIOS, run with every other scenario
by test_scenarios_model (and on the RTL by test/test.py).

Seeds. Thresholds were tuned while looking at seeds below 1,000,000 and
at the reviewer's seeds 7,770,000-9,000,100. The published study uses
seeds declared here before it was run (python3 tests/test_autodetect.py):

  clean, classifier only     100 per protocol   seeds 20,000,000 + 1000 k + i
  clean, end to end           20 per protocol   seeds 21,000,000 + ...
  impaired, classifier only  100 per protocol   seeds 22,000,000 + ...
  impaired, end to end        10 per protocol   seeds 23,000,000 + ...
  negatives, classifier only 100 per signal     seeds 24,000,000 + ...
  negatives, end to end       10 per signal     seeds 25,000,000 + ...

pytest runs a small slice of each (seeds 30,000,000 + ...) to stay under
a minute.

Real captures (declared 2026-12-05 21:40 UTC, before any tuning, and
before TEST was run with any of it). sw/pemu/realcaptures.py scores
autodetect on public sigrok-dumps captures, with the neural net's windows
and its VAL/TEST split by directory (crc32(dirname) % 3). The frozen
pre-tuning autodetect.py reproduces the v5 baseline exactly on VAL (29.4 %,
n = 143). All tuning uses VAL only. TEST is run once, at the end, for the
frozen copy ("before") and the final code ("after"), and these are the
numbers reported, whatever they are:
  - family-level accuracy, overall and per family (NRZ, MANCH, PULSE,
    PWMBIT, ONEWIRE, PERIODIC incl. clock-alone rows, BUS), and the
    per-family mean;
  - coverage (answered: not "unknown") and accuracy when answering;
  - confident coverage (not unknown, not ambiguous) and its accuracy;
  - negatives (no line code at all) answered "unknown";
  - fitter exceptions (crashes) per window.
The data are not in the repository; the test below runs only if the
dumps directory is given in PEMU_SIGROK_DUMPS.

Limits of what is tested: the recordings are at CLKDIV 0 (one test uses
CLKDIV 1); one wire holds at most 127 edges, two wires 63 each; edges must
be 6 ticks apart and gaps under 65,536 ticks; the signals run faster than
real time (a bit of 10-300 clocks); the impairments are jitter and one
glitch, not noise, ringing, ground bounce or a drifting clock.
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

PYTEST_SEED = 30_000_000


def _classify(trial, recs):
    return ad.classify2(*recs) if trial.two_wire else ad.classify(recs[0])


def run_ideal(gen, seed, impaired=False):
    gen = m.GENERATORS[gen] if isinstance(gen, str) else gen
    rng = random.Random(seed)
    trial = gen(rng)
    if impaired:
        m.impair(trial, rng)
    det = _classify(trial, m.ideal_recordings(trial))
    return trial, det, m.check(trial, det, live=False)


def run_chip(gen, seed, impaired=False, clkdiv=0):
    gen = m.GENERATORS[gen] if isinstance(gen, str) else gen
    rng = random.Random(seed)
    trial = gen(rng)
    if impaired:
        m.impair(trial, rng)
    det = asyncio.run(m.run_trial(ModelBench(), trial, clkdiv))
    return trial, det, m.check(trial, det, live=det.protocol != "unknown")


def study(gens, runner, n, seed0, impaired=False):
    """{signal: Counter}, failure examples. (Also study(runner, n, seed0).)"""
    if callable(gens):
        gens, runner, n, seed0 = m.GENERATORS, gens, runner, n
    rows, fails = {}, []
    for k, (name, gen) in enumerate(gens.items()):
        c = collections.Counter()
        for i in range(n):
            seed = seed0 + 1000 * k + i
            trial, det, problems = runner(gen, seed, impaired)
            c["trials"] += 1
            c["named " + det.protocol] += 1
            if not problems:
                c["right"] += 1
                c["ambiguous"] += det.ambiguous
            else:
                fails.append((name, seed, problems[:2]))
        rows[name] = c
    return rows, fails


def table(rows):
    lines = ["%-11s %6s %6s %5s  named as" % ("signal", "trials", "right", "amb.")]
    for name, c in rows.items():
        named = ", ".join(f"{k[6:]}: {v}" for k, v in sorted(c.items(), key=lambda kv: -kv[1])
                          if k.startswith("named "))
        lines.append("%-11s %6d %6d %5d  %s" % (name, c["trials"], c["right"], c["ambiguous"], named))
    return "\n".join(lines)


def _rate(rows):
    return sum(c["right"] for c in rows.values()) / sum(c["trials"] for c in rows.values())


def test_clean_ideal():
    rows, fails = study(m.GENERATORS, run_ideal, 5, PYTEST_SEED)
    print("\nclean, classifier only:\n" + table(rows))
    assert not fails, fails[:5]


def test_impaired_ideal():
    rows, fails = study(m.GENERATORS, run_ideal, 4, PYTEST_SEED + 100, impaired=True)
    print("\nimpaired (jitter + a glitch), classifier only:\n" + table(rows))
    assert _rate(rows) >= 0.9, fails[:5]


def test_negatives_ideal():
    rows, fails = study(m.NEGATIVES, run_ideal, 5, PYTEST_SEED + 200)
    print("\nnegatives, classifier only:\n" + table(rows))
    assert _rate(rows) >= 0.95, fails[:5]


@pytest.mark.parametrize("name", ["uart", "nec", "dshot", "i2c", "prbs"])
def test_impaired_chip(name):
    """Jitter and a glitch, end to end: the chip still names the signal and
    the auto-loaded decoder recovers most of the live data."""
    _, det, problems = run_chip(m.GENERATORS[name], PYTEST_SEED + 300 + len(name), True)
    assert not problems, problems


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
        await b.run_until(lambda: trial.phases[0].done() or max(s.edges for s in slots[:2]) >= most,
                          5_000_000)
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
        assert n >= 10 or n == len(i.intervals), (len(c.intervals), len(i.intervals))
        assert c.intervals[1:n] == i.intervals[1:n]


def test_wave_fast_path():
    """ideal_recordings computes Wave signals from their plans; stepping
    them clock by clock gives the same recordings."""
    for gens in (m.GENERATORS, m.NEGATIVES):
        for name, gen in gens.items():
            a = m.ideal_recordings(gen(random.Random(5)))
            b = m.ideal_recordings(gen(random.Random(5)), slow=True)
            for x, y in zip(a, b):
                assert (x.level0, x.intervals, x.end) == (y.level0, y.intervals, y.end), name


def test_coarser_tick():
    """CLKDIV 1 (2 clocks per tick): half the time resolution, twice the
    longest gap. Still named, measured and decoded."""
    for name in ("nec", "dmx"):
        _, det, problems = run_chip(m.GENERATORS[name], 400_000, clkdiv=1)
        assert not problems, problems


def test_glitch_filter():
    """A glitch (a 7-clock pulse) in a UART stream at 60 clocks per bit is
    filtered out: same bytes as without it."""
    rng = random.Random(1)
    data = [rng.randrange(256) for _ in range(12)]
    segs = []
    for v in data:
        segs += [(b, 60) for b in [0] + [(v >> i) & 1 for i in range(8)] + [1, 1]]
    k = 30
    lvl, dur = segs[k]
    glitched = segs[:k] + [(lvl, 20), (1 - lvl, 7), (lvl, dur - 27)] + segs[k + 1:]
    for s in (segs, glitched):
        w = m.Wave(s, 1, lead=900)
        tr = m.Trial("UART", [], [m.Phase([(w, 1)], lambda w=w: w.done, data)])
        det = ad.classify(m.ideal_recordings(tr)[0])
        assert det.protocol == "UART" and det.data == data, (det.protocol, det.data)
    assert det.params["glitches_filtered"] == 1


def test_uart_ascii_not_sliced_6n1():
    """ASCII letters sent 8N1 with idle (here 7 bits) between bytes also pass as 6N1
    (bit 6 sits where the stop bit would be, and the rest reads as a
    second frame of 0x3F), with twice the frames. The demo text 'ABCDEF...'
    was named 6N1 this way; it must be 8 data bits, no parity, with the
    bytes sent."""
    data = [ord(c) for c in "ABCDEFGHIJKLMNOPQRST"]
    segs = []
    for v in data:
        segs += [(b, 60) for b in [0] + [(v >> i) & 1 for i in range(8)] + [1] * 8]
    w = m.Wave(segs, 1, lead=900)
    tr = m.Trial("UART", [], [m.Phase([(w, 1)], lambda: w.done, data)])
    det = ad.classify(m.ideal_recordings(tr)[0])
    assert det.protocol == "UART" and (det.params["data_bits"], det.params["parity"]) == (8, "N"), \
        det.params
    # the 128-word recording may end before the last bytes
    assert len(det.data) >= 15 and det.data == data[:len(det.data)], det.data


def test_spi_fit_lone_first_pulse():
    """Regression (real captures: 68 windows crashed): a clock recording
    that begins with one long active-level pulse, more than 4 periods
    before the next, left fit_spi's first frame with no trailing edge in
    reach, and max() of nothing raised ValueError. Now it is just a frame
    without data."""
    ck = [100, 1000] + [1000 + 10 * k for k in range(1, 41)]        # rise, long high, then a burst
    ra = ad.Recording(0, [ck[0]] + [b - a for a, b in zip(ck, ck[1:])], end=2000)
    da = [1005 + 20 * k for k in range(1, 15)]
    rb = ad.Recording(0, [da[0]] + [b - a for a, b in zip(da, da[1:])], end=2000)
    for k in (0, 1):
        ad.fit_spi(ra, rb, k)                  # no exception
    ad.classify2(ra, rb)


@pytest.mark.skipif(not os.environ.get("PEMU_SIGROK_DUMPS"),
                    reason="real captures: set PEMU_SIGROK_DUMPS to a sigrok-dumps clone")
def test_real_captures_val():
    """The VAL split of the real captures (the split all tuning used): no
    fitter raises on any window, and family-level accuracy stays at the
    tuned level (58.0 % on 2026-12-05; the untuned code scored 29.4 %).
    TEST is not asserted here: it was run once, see docs/instruments.md."""
    from pemu import realcaptures as R
    rows = R.run(os.environ["PEMU_SIGROK_DUMPS"], ("VAL",))
    assert not [r for r in rows if r["kind"] == "crash"]
    assert R.summary(rows, "VAL")["acc"] >= 0.57


# ----- live decode hygiene -----

async def _run_keep_going(b, trial, extra, flush=True, clock=None, live_clocks=None):
    """Like more.autodetect.run_trial, but the signal keeps going after the
    recording's 128 words are full (as a real one does), for `extra` more
    clocks, so the recorder leaves words in its RX FIFO."""
    slots = m._slots(b)
    p1, p2 = trial.phases
    m._load(slots, p1)

    async def wait1():
        for s in slots:
            s.open = True
        await b.run_until(lambda: slots[0].edges >= 127, 5_000_000)
        await b.run(extra)                     # still open: more edges are recorded

    saved = ad.flush_fifos
    if not flush:                              # the bug, for the control run
        async def nothing(b):
            pass
        ad.flush_fifos = nothing
    try:
        recs = await ad.capture(b, wait1, 0, (ad.SIG_IN,))
        det = ad.classify(recs[0])
        m._load(slots, p2)

        async def wait2():
            for s in slots:
                s.open = True
            if live_clocks:
                await b.run(live_clocks)
            else:
                await b.run_until(p2.done, 5_000_000)

        await ad.live_decode(b, det, wait2, (ad.SIG_IN,), 0, clock)
    finally:
        ad.flush_fifos = saved
    return det


def test_live_ignores_leftover_recording():
    """Regression: a signal that goes on after the recording left up to 4
    words in the recorder's RX FIFO, and the decoder's DMA took them as
    live data (on the board, a PRBS check reported false bit errors). Now
    both FIFOs are flushed between the phases. The control runs without
    the flush show the test can see the bug: a UART byte stream decoded
    with stray bytes, and a PRBS check started from a stale mark (the bit
    count is wrong)."""
    trial = m.GENERATORS["uart"](random.Random(1))       # 8N1 from UartSource -> uart_rx
    det = asyncio.run(_run_keep_going(ModelBench(), trial, 3000))
    assert det.decoder == "uart_rx" and not m.check(trial, det), m.check(trial, det)
    trial = m.GENERATORS["uart"](random.Random(1))
    det = asyncio.run(_run_keep_going(ModelBench(), trial, 3000, flush=False))
    assert m.check(trial, det), "without the flush the stale words should show"

    want = (20_000 - 15 * 33) / 33                       # PRBS-15 at 33 clocks/bit, 15 idle bits
    for flush in (True, False):
        trial = m.GENERATORS["prbs"](random.Random(0))
        det = asyncio.run(_run_keep_going(ModelBench(), trial, 3000, flush, live_clocks=20_000))
        assert det.decoder == "bert_rx" and det.live == [0], det.live
        ok = abs(det.params["live_bits_checked"] - want) < 2
        assert ok == flush, (flush, det.params["live_bits_checked"], want)


def test_prbs_bits_checked_unwrapped():
    """bert_rx's bit count is TIME (16 bits) unwrapped with the host's
    clock: right over a run 2.5 TIME periods long (TIME read once, at the
    end), and None, not a wrong number, when the host's clock is too
    coarse to tell how often TIME wrapped."""
    trial = m.GENERATORS["prbs"](random.Random(0))       # PRBS-15, 33 clocks/bit, CLKDIV 2
    b = ModelBench()
    run = 3 * 65536 * 5 // 2                             # 2.5 TIME periods of 3-clock ticks
    det = asyncio.run(_run_keep_going(b, trial, 0, live_clocks=run))
    assert det.decoder == "bert_rx" and det.live == [0], (det.decoder, det.live)
    want = (run - 15 * 33) / 33                          # the source idles 15 bits first
    assert abs(det.params["live_bits_checked"] - want) < 3, det.params["live_bits_checked"]
    assert det.params["live_exact"] is False                 # longer than one TIME period

    trial = m.GENERATORS["prbs"](random.Random(0))
    b = ModelBench()
    coarse = lambda: (b.cycles // 400_000) * 400_000 / ad.CLK_HZ   # ticks every 8 ms
    det = asyncio.run(_run_keep_going(b, trial, 0, clock=coarse, live_clocks=run))
    assert det.params["live_bits_checked"] is None and det.live == [0], det.params


class _LoopbackBench(ModelBench):
    """The `wire --demo prbs` setup on the model: engine 1 keeps generating
    (prbs_tx, in loopback) whatever the host does with engine 0."""

    async def start(self, mask, loopback=False):
        from pemu.host import ctrl
        from pemu.model import A_CTRL
        await self.write(A_CTRL, ctrl(enable=mask | 2, loopback=True, restart=mask & 1))

    async def flush(self):
        from pemu.host import ctrl
        from pemu.model import A_CTRL
        await self.write(A_CTRL, ctrl(enable=2, loopback=True, flush=1))


def test_recording_level_at_any_start_phase():
    """Regression (the flaky `wire --demo prbs`): record.pasm used to read
    its starting level two ticks before its first edge wait armed, so a
    signal already running could slip an edge in between and every recorded
    level came out inverted (see test_replay_race in tests/test_record.py).
    Started at every clock of a 22-clock PRBS bit, the recording is always
    the true sequence, never its inverse."""
    from pemu.host import ctrl
    from pemu.model import A_CTRL
    from pemu.more import bert
    ref = bert.ref_prbs(7, 127, inverted=False)
    for phase in range(22):
        b = _LoopbackBench()
        cfg = bert.tx_cfg(7, seed=1, clkdiv=1)
        cfg.out_base = ad.SIG_IN
        asyncio.run(b.setup(1, bert.tx_program(7), 0, cfg))
        asyncio.run(b.write(A_CTRL, ctrl(enable=2, loopback=True, restart=2)))
        asyncio.run(b.run(1000 + phase))

        async def wait():
            await b.run(300 * 22)

        rec, = asyncio.run(ad.capture(b, wait))
        bits, _ = ad.nrz_bits(rec, 22)
        assert bert.is_phase_of(bits[:100], ref), phase


def test_prbs_loopback_live_is_clean():
    """The flaky `wire --demo prbs` case, made deterministic: engine 1 sends
    PRBS-7 in loopback, engine 0 records it, names it and checks it live
    with bert_rx. 25 runs with random generator rates (CLKDIV 0-1), random
    host delays between every step (so the recorder, the checker and the
    generator meet at random tick phases) and live runs from 0.1 to 2.2
    TIME periods: never a false error, and the bit count is right."""
    from pemu.host import ctrl
    from pemu.model import A_CTRL
    from pemu.more import bert
    rng = random.Random(77)
    for run in range(25):
        div = rng.randrange(2)
        b = _LoopbackBench()
        cfg = bert.tx_cfg(7, seed=rng.randrange(1, 128), clkdiv=div)
        cfg.out_base = ad.SIG_IN
        asyncio.run(b.setup(1, bert.tx_program(7), 0, cfg))
        asyncio.run(b.write(A_CTRL, ctrl(enable=2, loopback=True, restart=2)))
        asyncio.run(b.run(rng.randrange(1, 3000)))
        live = rng.randrange(6554 * (div + 1), 144_000 * (div + 1))

        async def wait_capture():
            await b.run(rng.randrange(1, 500))
            await b.run(330 * 11 * (div + 1))          # past the 127 edges

        async def wait_live():
            await b.run(live)

        det = asyncio.run(ad.what_is_this_wire(b, wait_capture, wait_live))
        assert det.protocol == "PRBS-7" and det.decoder == "bert_rx", (run, det.protocol, det.decoder)
        assert det.live == [0], (run, div, det.live)
        # bert_rx counts from the stream's first edge after its restart, and
        # the host's register accesses add a few clocks: a few bits under
        # the estimate (a wrong TIME wrap would be ~6,000 bits off)
        want = live / (11 * (div + 1))
        assert -6 < det.params["live_bits_checked"] - want < 2, (run, det.params, want)


# ----- VCD export -----

def _chip_trial(name, seed):
    trial = m.GENERATORS[name](random.Random(seed))
    det = asyncio.run(m.run_trial(ModelBench(), trial))
    assert not m.check(trial, det), m.check(trial, det)
    return trial, det


def _samples(vcd_sig, ts_ps, clk_hz):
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


@pytest.mark.parametrize("seed", [11, 12, 13, 14])
def test_vcd_sigrok_uart(seed):
    """A UART recording, exported as VCD and read back, decoded by sigrok's
    own UART decoder at the baud rate, framing and polarity PEMU *detected*:
    the same bytes."""
    sigrok = _sigrok()
    trial, det = _chip_trial("uart", seed)
    q = det.params
    sig, ts = ad.from_vcd(ad.to_vcd(det.recordings))
    tr = _samples(list(sig.values()), ts, ad.CLK_HZ)
    opts = {"baudrate": ad.CLK_HZ / q["bit_clocks"], "data_bits": q["data_bits"],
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
    tr = _samples(list(sig.values()), ts, ad.CLK_HZ)
    scl = 0 if det.params["scl"] == "a" else 1
    r = sigrok.decode("i2c", tr, {"scl": scl, "sda": 1 - scl}, ad.CLK_HZ)
    data = [d[1][0] for *_, kind, d in r if kind == "ann" and d[0] in ("data-write", "data-read")]
    want = ["Data %s: %02X" % (rw, v) for _, rw, payload, _ in det.data for v in payload]
    assert data == want, (data, want)

    _, det = _chip_trial("nec", 7)
    sig, ts = ad.from_vcd(ad.to_vcd(det.recordings))
    tr = _samples(list(sig.values()), ts, ad.CLK_HZ)
    rate = det.params["unit_clocks"] / 562.5e-6         # the *detected* unit = 562.5 us
    r = sigrok.decode("ir_nec", tr, {"ir": 0}, rate, {"polarity": "active-low"})
    got = [d[1][0] for *_, kind, d in r if kind == "ann" and d[0] in ("addr", "cmd", "repeat-code")]
    want = []
    for item in det.data:
        want += ["Repeat code"] if item[0] == "repeat" else \
            ["Address: 0x%02X" % item[1], "Command: 0x%02X" % item[2]]
    assert got == want, (got, want)


if __name__ == "__main__":
    # the declared study (see the module docstring); scale with argv[1]
    scale = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
    plan = [("clean, classifier only", m.GENERATORS, run_ideal, 100, 20_000_000, False),
            ("clean, end to end on the chip model", m.GENERATORS, run_chip, 20, 21_000_000, False),
            ("impaired, classifier only", m.GENERATORS, run_ideal, 100, 22_000_000, True),
            ("impaired, end to end", m.GENERATORS, run_chip, 10, 23_000_000, True),
            ("negatives, classifier only", m.NEGATIVES, run_ideal, 100, 24_000_000, False),
            ("negatives, end to end", m.NEGATIVES, run_chip, 10, 25_000_000, False)]
    for title, gens, runner, n, seed0, imp in plan:
        n = max(1, round(n * scale))
        rows, fails = study(gens, runner, n, seed0, imp)
        print(f"\n{title}, {n} per signal (seeds {seed0:,} + 1000 k + i): "
              f"{_rate(rows):.1%} right\n" + table(rows), flush=True)
        for f in fails[:12]:
            print("  FAIL", str(f)[:260], flush=True)
