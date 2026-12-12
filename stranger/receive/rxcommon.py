"""Receive round (RECEIVE-PREREG.md): what joins a hidden test to a hand-in.

Used in three places, unchanged:
  - the examiner's selftest (selftest.py), to judge the generator's signal
    with the real decoder and to show the judge rejects wrong answers;
  - the programmer's runner (run_receive.py), to play the programmer's own
    signal into a hand-in on the model under the same host rule;
  - the attempt.py that `receive.py build` writes for each hand-in, so that
    stranger/judge.py, the sigrok-cli replay and test/stranger_rtl.py (RTL)
    judge a receive hand-in like any earlier attempt.

Nothing here knows any protocol.

A hidden test (stranger/rx/<decoder>/hidden.py) defines:
    DECODER, CHANNELS, OPTIONS, ANNOTATION, SAMPLERATE   as in judge.py
    STACK = ()                       optional, as in judge.py
    def messages(rng) -> list        the test messages (JSON-able), from rng
    def payload_bits(msg) -> int     the information in one message, in bits
    def expected(msgs) -> list[str]  the decoder texts of ANNOTATION, in order
    def stimulus(msgs, rng, corner=None) -> list[int]
                                     the signal that carries msgs: one int
                                     per clock, CHANNELS bits set; timing
                                     drawn from rng inside the spec's
                                     tolerance, or held at one named corner
    CORNERS = ["fast", "slow", ...]  the tolerance corners (at least two)
    TAIL_CLOCKS                      idle clocks recorded after the signal

A hand-in (stranger/<decoder>-rx/handin.py) defines:
    async def setup(bench)           load firmware, configure, start; the
                                     signal is idle until setup returns
    async def receive(bench, info)   the signal plays while this runs;
                                     info = {"clocks": n, "messages": k};
                                     returns the k messages it received

Trace and stimulus bits: 0-7 are the uio wires, 16-23 are ui_in[0..7] as
the signal drives them. A signal may use ui_in[0..3] and ui_in[7] (bits
16-19, 23; ui_in[4..6] are the host's SPI pins) and uio pins 0-7.
"""
import difflib
import importlib.util
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# The host rule (RECEIVE-PREREG.md, "Host"). While receive() runs, every host
# read counts one word (status polls included) and every host write counts
# one. For k messages with payload bits b1..bk, with W = sum(ceil(bi/8) + 4):
READS_PER_W, READS_EXTRA = 4, 64       # reads  <= 4 W + 64
WRITES_PER_W, WRITES_EXTRA = 1, 16     # writes <= W + 16
SETUP_CLOCKS = 2_000_000               # setup() may take this many clocks
GRACE_CLOCKS = 2_000_000               # receive() must return this many clocks
#                                        after the signal's last sample, at most
LEAD_CLOCKS = 2_000                    # the signal's first value is held this
#                                        long after setup() returns
USABLE_BITS = 0xFF | 0x0F << 16 | 1 << 23      # uio 0-7, ui_in 0-3 and 7


def _model():
    from pemu import model as M
    return M


def pin_addresses():
    M = _model()
    regs = {M.A_PIN_OUT, M.A_PIN_OE, M.A_PIN_SET, M.A_PIN_CLR, M.A_PIN_LATE}
    for base in (0x40, 0x50):           # engine_base(e) for every engine (BANK selects 2/3)
        regs |= {base + M.R_PINMAP, base + M.R_PINCFG}
    return regs


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def words(H, msgs):
    return sum(math.ceil(int(H.payload_bits(m)) / 8) + 4 for m in msgs)


def channel_mask(channels):
    mask = 0
    for bit in channels.values():
        mask |= 1 << bit
    return mask


class Playback:
    """Drives a recorded signal into the chip's input pins, one sample per
    clock. Before start() it holds the signal's first value; after the last
    sample it holds the last value. ui_in bits are driven by bench.ui()
    devices; uio pins are pulled low for a 0 and released (the bench's
    pull-up gives 1) for a 1, so the same device works on the model bench
    and on the RTL bench. `disturbed` counts clocks on which a uio signal
    pin did not show the signal's value (the chip drove it)."""

    def __init__(self, samples, mask):
        if not samples:
            raise ValueError("empty signal")
        if mask & ~USABLE_BITS or not mask:
            raise ValueError(f"signal pins {mask:#x}: only uio 0-7 (bits 0-7) and "
                             "ui_in 0-3, 7 (bits 16-19, 23) can carry a signal")
        self.samples, self.mask = samples, mask
        self.uio_mask = mask & 0xFF
        self.ui_bits = [k for k in range(8) if mask >> (16 + k) & 1]
        self.pos = -1                  # -1: not started
        self.lead = 0
        self.disturbed = 0
        self.first_disturbed = None
        self._cur = samples[0]
        self._prev = None              # the value the wires should show now

    def attach(self, bench):
        bench.gpio(self)               # stepped first, once per clock: advances
        for k in self.ui_bits:
            bench.ui(_UiBit(self, k), k)
        # bench.ui() starts every line high and uio pins start released; put
        # the signal's first value on the pins from the very first clock, so
        # a line that idles low shows no pulse at clock 0
        first = self.samples[0]
        bench.ui_drive = (bench.ui_drive & ~(self.mask >> 16)) | (first >> 16 & self.mask >> 16)
        bench.dev_low |= ~first & self.uio_mask
        self._prev = first
        return self

    def start(self, lead=LEAD_CLOCKS):
        self.pos, self.lead = 0, lead

    @property
    def started(self):
        return self.pos >= 0

    @property
    def done(self):
        return self.pos >= len(self.samples)

    def step(self, wires):
        if self._prev is not None and (wires ^ self._prev) & self.uio_mask:
            self.disturbed += 1
            if self.first_disturbed is None:
                self.first_disturbed = self.pos
        if self.pos >= 0:
            if self.lead:
                self.lead -= 1
            elif self.pos < len(self.samples):
                self._cur = self.samples[self.pos]
                self.pos += 1
        self._prev = self._cur
        return ~self._cur & self.uio_mask


class _UiBit:
    def __init__(self, pb, k):
        self.pb, self.k = pb, k

    def step(self, wires):
        return self.pb._cur >> (16 + self.k) & 1


class HostGuard:
    """Counts host reads and writes while a hand-in's receive() runs."""

    def __init__(self, bench):
        M = _model()
        self.bench = bench
        self.pins, self.pin_in = pin_addresses(), M.A_PIN_IN
        self.on = False
        self.reads = self.writes = 0
        self.problems = []
        self.check = lambda: None      # raises past the clock limit (set by run())
        self._saved = {}
        for name, hook in (("write", self._write), ("read", self._read),
                           ("write_burst", self._write_burst), ("read_burst", self._read_burst)):
            inner = getattr(bench, name, None)
            if inner is not None:
                self._saved[name] = inner
                setattr(bench, name, hook)

    def _note(self, text):
        if text not in self.problems:
            self.problems.append(text)

    def _w(self, addr, n):
        self.check()
        if self.on:
            self.writes += n
            if addr in self.pins:
                self._note(f"receive: host wrote pin register 0x{addr:02X}")

    def _r(self, addr, n):
        self.check()
        if self.on:
            self.reads += n
            if addr == self.pin_in:
                self._note("receive: host read PIN_IN")

    async def _write(self, addr, value):
        self._w(addr, 1)
        return await self._saved["write"](addr, value)

    async def _write_burst(self, addr, values):
        values = list(values)
        self._w(addr, len(values))
        return await self._saved["write_burst"](addr, values)

    async def _read(self, addr, pop=True):
        self._r(addr, 1)
        return await self._saved["read"](addr, pop)

    async def _read_burst(self, addr, n):
        self._r(addr, n)
        return await self._saved["read_burst"](addr, n)

    def restore(self):
        for name, inner in self._saved.items():
            setattr(self.bench, name, inner)


def matched(got, truth):
    """How many of truth's messages got has, in order (longest common
    subsequence of equal messages)."""
    a = [json.dumps(m, sort_keys=True) for m in got]
    b = [json.dumps(m, sort_keys=True) for m in truth]
    return sum(blk.size for blk in difflib.SequenceMatcher(None, a, b, autojunk=False)
               .get_matching_blocks())


async def run(bench, samples, mask, A, n_messages, read_limit, write_limit, tail=0):
    """Play `samples` into hand-in A on `bench` under the host rule.
    Returns (got, report): got is what receive() returned (None if it did
    not return a list), report has the counts and the list of problems."""
    pb = Playback(samples, mask).attach(bench)
    g = HostGuard(bench)
    inner_run = bench.run
    deadline = [bench.cycles + SETUP_CLOCKS]
    phase = ["setup"]

    def check():
        if bench.cycles > deadline[0]:
            raise TimeoutError(f"{phase[0]} ran past its clock limit")

    async def capped_run(n):
        check()
        return await inner_run(n)
    bench.run = capped_run
    g.check = check
    got, problems = None, []
    try:
        await A.setup(bench)
        if bench.cycles > deadline[0]:
            raise TimeoutError("setup ran past its clock limit")
        phase[0] = "receive"
        pb.start()
        g.on = True
        deadline[0] = bench.cycles + LEAD_CLOCKS + len(samples) + GRACE_CLOCKS
        got = await A.receive(bench, {"clocks": LEAD_CLOCKS + len(samples), "messages": n_messages})
        g.on = False
        if bench.cycles > deadline[0]:
            raise TimeoutError("receive ran past its clock limit")
    except TimeoutError as e:
        problems.append(f"{phase[0]}: {e}")
    except Exception as e:              # noqa: BLE001 - a hand-in that raises is a FAIL
        problems.append(f"{phase[0]}: hand-in raised {e!r}")
    finally:
        g.on = False
        g.check = lambda: None
        g.restore()
        bench.run = inner_run
    # play the rest of the signal (a hand-in that returned early, or raised),
    # so the recorded trace always holds the whole signal for the decoder
    left = (pb.lead + len(samples) - pb.pos if pb.started else LEAD_CLOCKS + len(samples))
    if not pb.started:
        pb.start()
    await inner_run(max(left, 0) + tail)
    problems += g.problems
    if g.reads > read_limit:
        problems.append(f"receive: {g.reads} host reads, limit {read_limit}")
    if g.writes > write_limit:
        problems.append(f"receive: {g.writes} host writes, limit {write_limit}")
    if pb.disturbed:
        problems.append(f"listen only: the chip drove a signal pin on {pb.disturbed} clocks "
                        f"(first at signal clock {pb.first_disturbed})")
    try:
        got = json.loads(json.dumps(got))
        if not isinstance(got, list):
            raise TypeError("not a list")
    except (TypeError, ValueError) as e:
        if not any("raised" in p or "clock limit" in p for p in problems):
            problems.append(f"receive: returned {type(got).__name__}, not a JSON-able list ({e})")
        got = None
    return got, {"reads": g.reads, "read_limit": read_limit, "writes": g.writes,
                 "write_limit": write_limit, "disturbed": pb.disturbed, "problems": problems}


def make_stimulus(H, msgs, rng, corner=None):
    """The hidden test's signal for msgs, checked for shape. The timing
    generator is its own random.Random, seeded from rng, so the messages do
    not depend on how much randomness the timing uses."""
    trng = random.Random(rng.getrandbits(64))
    samples = H.stimulus(msgs, trng, corner)
    mask = channel_mask(H.CHANNELS)
    if not isinstance(samples, list) or not samples:
        raise ValueError("stimulus() must return a non-empty list of ints")
    return samples, mask


async def scenario(bench, rng, H, A, corner=None):
    """judge.py's scenario for a receive hand-in: the hidden test's messages
    and signal, the hand-in's firmware and host code. Returns the decoder
    texts the SIGNAL must show (so judge.py, sigrok-cli and the RTL rerun
    also prove the signal carried the messages); raises, which judge.py
    reports as a FAIL with the reason, unless the hand-in returned exactly
    the messages and kept the host rule. RX_OUT=<dir> also writes
    <dir>/<decoder>.rx.json with the counts either way."""
    msgs = json.loads(json.dumps(H.messages(rng)))
    samples, mask = make_stimulus(H, msgs, rng, corner)
    w = words(H, msgs)
    got, rep = await run(bench, samples, mask, A, len(msgs),
                         READS_PER_W * w + READS_EXTRA, WRITES_PER_W * w + WRITES_EXTRA,
                         getattr(H, "TAIL_CLOCKS", 0))
    n = matched(got or [], msgs)
    exact = got == msgs
    rep.update({"decoder": H.DECODER, "corner": corner, "messages": len(msgs),
                "returned": None if got is None else len(got), "matched": n, "exact": exact,
                "signal_clocks": len(samples), "bench": type(bench).__name__,
                "verdict": "PASS" if exact and not rep["problems"] else "FAIL"})
    out = os.environ.get("RX_OUT")
    if out:
        os.makedirs(out, exist_ok=True)
        tag = f".{corner}" if corner else ""
        with open(os.path.join(out, f"{H.DECODER}{tag}.rx.json"), "w") as f:
            json.dump(dict(rep, got=got, truth=msgs), f, indent=1)
    scenario.last = rep
    problems = list(rep["problems"])
    if not exact:
        problems.insert(0, f"received {n} of {len(msgs)} messages right "
                           f"({'nothing' if got is None else len(got)} returned)")
    if problems:
        raise AssertionError("receive: " + "; ".join(problems[:6]))
    return list(H.expected(msgs))


SHIM = '''"""Receive-round hand-in, joined to its hidden test by stranger/receive.py build.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the hidden test is stranger/rx/{decoder}/hidden.py."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STR = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_STR, "..", "sw"))
sys.path.insert(0, os.path.join(_STR, "receive"))
import rxcommon as _rx                      # noqa: E402

_H = _rx.load(os.path.join(_STR, "rx", "{decoder}", "hidden.py"), "rx_hidden_{ident}")
_A = _rx.load(os.path.join(_HERE, "handin.py"), "rx_handin_{ident}")

DECODER = _H.DECODER
CHANNELS = _H.CHANNELS
OPTIONS = getattr(_H, "OPTIONS", {{}})
STACK = tuple(getattr(_H, "STACK", ()))
SAMPLERATE = _H.SAMPLERATE
ANNOTATION = _H.ANNOTATION


async def scenario(b, rng):
    return await _rx.scenario(b, rng, _H, _A)
'''


def shim(decoder):
    return SHIM.format(decoder=decoder, ident=decoder.replace("-", "_"))


if __name__ == "__main__":
    sys.exit(__doc__)
