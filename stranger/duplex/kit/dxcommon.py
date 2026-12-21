"""DUPLEX round (DUPLEX-PREREG.md): what joins a hand-in to the device on
the other end of the wires. Nothing here knows the protocol.

Used, unchanged, by the programmer's runner (run_duplex.py, with a peer the
programmer writes) and by the judge (stranger/duplex.py, with the
reference's peer), on the model and on the RTL.

Wire k of the spec is chip pin k (uio[k]), every wire, both directions. The
pins have pull-ups: a pin nobody drives reads 1. The peer is a bench device
on those pins: each clock it sees the pins and says which it pulls low.

A peer object has:
    step(wires) -> int     called once per clock with the pin levels of that
                           clock (bit k = uio[k]); returns the mask of pins
                           it pulls low from the NEXT clock on
    idle_low               (optional) mask of pins it holds low from clock 0
    start()                (optional) called when setup() returns
    done                   (optional) True once it has nothing more to send

A hand-in (handin.py) defines, for the task "ask" (the chip is the asker):
    async def setup(bench)
    async def send(bench, msg) -> outcome    one message; returns the outcome
                                             in the spec's JSON form
    async def finish(bench)                  optional
and for the task "answer" (the chip is the answerer):
    async def setup(bench)
    async def receive(bench, info) -> list   runs while the asker talks;
                                             info = {"clocks": n, "requests": k}
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import rxcommon as RX                        # noqa: E402  (HostGuard: counts reads and writes)

SETUP_CLOCKS = 2_000_000       # setup() may take this many clocks
LEAD_CLOCKS = 2_000            # answer: the asker's first request starts at least this long after setup()
GRACE_CLOCKS = 2_000_000       # answer: receive() must return this long after info["clocks"], at most
MAX_CLOCKS = 16_000_000        # ask: the whole run
TAIL_CLOCKS = 100_000          # recorded after the hand-in is done
# Host rule. Every host read and write counts one word (status polls too).
#   ask, per send():   writes <= ceil(bits / 8) + 4,  reads <= 4 * (ceil(bits / 8) + 4) + 16
#   ask, finish():     writes <= 4, reads <= 16
#   answer, receive(): with W = sum over the asker's requests (repeats too) of ceil(bits / 8) + 4:
#                      reads <= 4 W + 64, writes <= W + 16
# Never, in send(), finish() or receive(): a read of PIN_IN; a write to PIN_OUT,
# PIN_OE, PIN_SET, PIN_CLR, PIN_LATE or an engine's PINMAP or PINCFG.
ASK_SLACK, ASK_READS_PER, ASK_READS_EXTRA = 4, 4, 16
FINISH_WRITES, FINISH_READS = 4, 16


def words(bits):
    return math.ceil(int(bits) / 8) + 4


class Recorder:
    """Every clock's pins: bits 0-7 uio, 8-14 uo_out[0..6]."""

    def __init__(self):
        self.samples = []

    def step(self, wires):
        self.samples.append(wires & 0xFFFF)


def attach(bench, peer):
    bench.gpio(peer)
    bench.dev_low |= getattr(peer, "idle_low", 0) & 0xFF
    return peer


def _cap(bench, limit_of, phase):
    inner = bench.run

    async def capped(n):
        if bench.cycles > limit_of():
            raise TimeoutError(f"{phase[0]} ran past its clock limit")
        return await inner(n)
    bench.run = capped
    return inner


def _json(v):
    try:
        return json.loads(json.dumps(v))
    except (TypeError, ValueError):
        return None


async def run_ask(bench, peer, A, msgs, bits):
    """The chip asks. Returns (outcomes, report); report["setup_end"] is the
    clock the judged capture starts at."""
    attach(bench, peer)
    g = RX.HostGuard(bench)
    phase, limit = ["setup"], [bench.cycles + SETUP_CLOCKS]
    inner = _cap(bench, lambda: limit[0], phase)

    def check():
        if bench.cycles > limit[0]:
            raise TimeoutError(f"{phase[0]} ran past its clock limit")
    g.check = check
    outcomes, problems, log, setup_end = [], [], [], None

    def close(name, wl, rl):
        log.append((name, g.writes, wl, g.reads, rl))
        if g.writes > wl:
            problems.append(f"{name}: {g.writes} host writes, limit {wl}")
        if g.reads > rl:
            problems.append(f"{name}: {g.reads} host reads, limit {rl}")
        g.on = False
    try:
        await A.setup(bench)
        check()
        setup_end = bench.cycles
        limit[0] = MAX_CLOCKS
        if hasattr(peer, "start"):
            peer.start()
        for k, m in enumerate(msgs):
            phase[0] = f"send #{k}"
            g.reads = g.writes = 0
            g.on = True
            out = await A.send(bench, m)
            w = words(bits[k])
            close(phase[0], w - 4 + ASK_SLACK, ASK_READS_PER * w + ASK_READS_EXTRA)
            outcomes.append(_json(out))
        if hasattr(A, "finish"):
            phase[0] = "finish"
            g.reads = g.writes = 0
            g.on = True
            await A.finish(bench)
            close("finish", FINISH_WRITES, FINISH_READS)
    except TimeoutError as e:
        problems.append(str(e))
    except Exception as e:              # noqa: BLE001 - a hand-in that raises is a FAIL
        problems.append(f"{phase[0]}: hand-in raised {e!r}")
    finally:
        g.on = False
        g.check = lambda: None
        g.restore()
        bench.run = inner
    await inner(TAIL_CLOCKS)
    problems += [p.replace("receive:", "host:") for p in g.problems]
    if setup_end is None:
        problems.append("setup() did not return")
    return outcomes, {"problems": problems, "host_words": log, "setup_end": setup_end, "clocks": bench.cycles}


async def run_answer(bench, peer, A, info, bits):
    """The chip answers. Returns (got, report)."""
    attach(bench, peer)
    g = RX.HostGuard(bench)
    phase, limit = ["setup"], [bench.cycles + SETUP_CLOCKS]
    inner = _cap(bench, lambda: limit[0], phase)

    def check():
        if bench.cycles > limit[0]:
            raise TimeoutError(f"{phase[0]} ran past its clock limit")
    g.check = check
    W = sum(words(b) for b in bits)
    rl, wl = RX.READS_PER_W * W + RX.READS_EXTRA, RX.WRITES_PER_W * W + RX.WRITES_EXTRA
    got, problems, setup_end = None, [], None
    try:
        await A.setup(bench)
        check()
        setup_end = bench.cycles
        phase[0] = "receive"
        if hasattr(peer, "start"):
            peer.start()
        g.on = True
        limit[0] = bench.cycles + int(info["clocks"]) + GRACE_CLOCKS
        got = await A.receive(bench, dict(info))
        g.on = False
        check()
    except TimeoutError as e:
        problems.append(str(e))
    except Exception as e:              # noqa: BLE001
        problems.append(f"{phase[0]}: hand-in raised {e!r}")
    finally:
        g.on = False
        g.check = lambda: None
        g.restore()
        bench.run = inner
    if setup_end is not None:           # let the asker finish its script, so the capture is whole
        left = setup_end + int(info["clocks"]) - bench.cycles
        await inner(max(left, 0) + TAIL_CLOCKS)
    problems += [p.replace("receive:", "host:") for p in g.problems]
    if g.reads > rl:
        problems.append(f"receive: {g.reads} host reads, limit {rl}")
    if g.writes > wl:
        problems.append(f"receive: {g.writes} host writes, limit {wl}")
    if setup_end is None:
        problems.append("setup() did not return")
    got = _json(got)
    if not isinstance(got, list):
        problems.append("receive() did not return a list")
        got = None
    return got, {"problems": problems, "reads": g.reads, "read_limit": rl, "writes": g.writes,
                 "write_limit": wl, "setup_end": setup_end, "clocks": bench.cycles}
