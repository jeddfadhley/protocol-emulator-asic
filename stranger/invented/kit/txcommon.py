"""Invented-protocols round, transmit hand-ins: Round 5's r5common.py (branch
stranger-round5, ROUND5-PREREG.md), with two changes: run() records the clock
at which setup() returned (run.setup_end), from which the judged capture
starts; and the generated shim below is not used (invented.py writes its own).

Round 5 (ROUND5-PREREG.md): what joins a hidden test to a hand-in.

Used in three places, unchanged:
  - the examiner's selftest (selftest.py), to judge synthetic waveforms;
  - the programmer's runner (run_handin.py), to run a hand-in on the model
    with the same host-word rule the judge applies (no decoding there);
  - the attempt.py that `round5.py build` writes for each hand-in, so that
    stranger/judge.py, sigrok.yaml's sigrok-cli replay, test/stranger_rtl.py
    (RTL) and stranger/controls.py (corrupted captures, one-number mutants)
    all judge a round-5 hand-in exactly like any earlier attempt.

Nothing here knows any protocol.

A hidden test (stranger/r5/<decoder>/hidden.py) defines:
    DECODER, CHANNELS, OPTIONS, ANNOTATION, SAMPLERATE   as in judge.py
    STACK = ()                       optional, as in judge.py
    def messages(rng) -> list        the test messages (JSON-able), from rng
    def payload_bits(msg) -> int     the information in one message, in bits
    def expected(msgs) -> list[str]  the decoder texts of ANNOTATION, in order
    def limits(samples, msgs) -> list[str]   spec timing problems ([] = none)
    def synth(msgs) -> list[int]     a known-good waveform (one int per clock)
    BROKEN = {name: f(msgs) -> list[int]}    at least two broken waveforms
    def peers(bench)                 optional: device models that reply
    MAX_CLOCKS                       the longest trace a hand-in may take
    TAIL_CLOCKS                      idle clocks recorded after finish()

A hand-in (stranger/<decoder>-r5/handin.py) defines:
    async def setup(bench)           load firmware, configure, start
    async def send(bench, msg)       give the chip one message (payload only)
    async def finish(bench)          optional: until the last message is out
"""
import importlib.util
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# The host-word rule (ROUND5-PREREG.md, "Host words"). During send() every
# host write counts one word; a message may use at most
# ceil(payload_bits / 8) + SLACK words. finish() may use FINISH_WORDS.
# Writes to the pin registers, or to an engine's pin map or pin config, are
# not allowed during send() or finish(): pins move only by firmware.
SLACK = 4
FINISH_WORDS = 4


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


def budget(H, msg):
    return math.ceil(int(H.payload_bits(msg)) / 8) + SLACK


class HostGuard:
    """Counts host writes while a hand-in's send() or finish() runs."""

    def __init__(self, bench):
        self.bench, self.inner = bench, bench.write
        self.pins = pin_addresses()
        self.phase, self.limit, self.used = "setup", None, 0
        self.problems, self.log = [], []
        bench.write = self._write
        # the RTL bench has write_burst (hostapi.ram_write uses it): count each word
        self.inner_burst = getattr(bench, "write_burst", None)
        if self.inner_burst is not None:
            bench.write_burst = self._burst

    async def _write(self, addr, value):
        if self.phase != "setup":
            self.used += 1
            if addr in self.pins:
                self.problems.append(f"{self.phase}: host wrote pin register 0x{addr:02X}")
        return await self.inner(addr, value)

    async def _burst(self, addr, values):
        values = list(values)
        if self.phase != "setup":
            self.used += len(values)
            if addr in self.pins:
                self.problems.append(f"{self.phase}: host wrote pin register 0x{addr:02X}")
        return await self.inner_burst(addr, values)

    def begin(self, phase, limit):
        self.phase, self.limit, self.used = phase, limit, 0

    def end(self):
        self.log.append((self.phase, self.used, self.limit))
        if self.limit is not None and self.used > self.limit:
            self.problems.append(f"{self.phase}: {self.used} host writes, limit {self.limit}")
        self.phase = "after"

    def restore(self):
        self.bench.write = self.inner
        if self.inner_burst is not None:
            self.bench.write_burst = self.inner_burst


def trace_of(bench):
    for m in getattr(bench, "monitors", []):
        if hasattr(m, "samples"):
            return m.samples
    return None


async def run(bench, H, A, msgs):
    """Run hand-in A on bench with messages msgs under the host-word rule.
    Returns the list of problems (empty = none)."""
    run.setup_end = None
    if hasattr(H, "peers"):
        H.peers(bench)
    g = HostGuard(bench)
    # a hand-in that waits past MAX_CLOCKS is stopped there (a FAIL), so a
    # hung finish() cannot run forever on the model or the RTL
    inner_run = bench.run

    async def capped_run(n):
        if bench.cycles > H.MAX_CLOCKS:
            raise TimeoutError(f"past MAX_CLOCKS {H.MAX_CLOCKS}")
        return await inner_run(n)
    bench.run = capped_run
    try:
        await A.setup(bench)
        run.setup_end = bench.cycles
        for k, m in enumerate(msgs):
            g.begin(f"send #{k}", budget(H, m))
            await A.send(bench, m)
            g.end()
            if bench.cycles > H.MAX_CLOCKS:
                break
        if hasattr(A, "finish"):
            g.begin("finish", FINISH_WORDS)
            await A.finish(bench)
            g.end()
        g.phase = "after"
        await inner_run(getattr(H, "TAIL_CLOCKS", 0))
    except TimeoutError as e:
        g.problems.append(f"{g.phase}: {e}")
    finally:
        g.restore()
        bench.run = inner_run
    problems = list(g.problems)
    if run.setup_end is None:
        problems.append("setup() did not return")
    if bench.cycles > H.MAX_CLOCKS:
        problems.append(f"{bench.cycles} clocks, more than MAX_CLOCKS {H.MAX_CLOCKS}")
    return problems, g.log


async def scenario(bench, rng, H, A):
    """judge.py's scenario for a round-5 hand-in: the hidden test's messages,
    the hand-in's host code, the hidden test's expected texts. Host-word or
    spec-limit problems raise, so judge.py reports a FAIL with the reason."""
    msgs = H.messages(rng)
    json.dumps(msgs)
    problems, _ = await run(bench, H, A, msgs)
    samples = trace_of(bench)
    if samples is not None and not problems:
        problems += list(H.limits(samples, msgs))
    if problems:
        raise AssertionError("round 5: " + "; ".join(problems[:6]))
    return list(H.expected(msgs))


SHIM = '''"""Round 5 hand-in, joined to its hidden test by stranger/round5.py build.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the hidden test is stranger/r5/{decoder}/hidden.py."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STR = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_STR, "..", "sw"))
sys.path.insert(0, os.path.join(_STR, "round5"))
import r5common as _r5                      # noqa: E402

_H = _r5.load(os.path.join(_STR, "r5", "{decoder}", "hidden.py"), "r5_hidden_{ident}")
_A = _r5.load(os.path.join(_HERE, "handin.py"), "r5_handin_{ident}")

DECODER = _H.DECODER
CHANNELS = _H.CHANNELS
OPTIONS = getattr(_H, "OPTIONS", {{}})
STACK = tuple(getattr(_H, "STACK", ()))
SAMPLERATE = _H.SAMPLERATE
ANNOTATION = _H.ANNOTATION


async def scenario(b, rng):
    return await _r5.scenario(b, rng, _H, _A)
'''


def shim(decoder):
    return SHIM.format(decoder=decoder, ident=decoder.replace("-", "_"))


if __name__ == "__main__":
    sys.exit(__doc__)
