"""record.pasm on a signal that is already running.

The first record.pasm read word 0 (the starting level) two ticks before
its first `wait any edge` armed. On a signal that was already running, an
edge in between was taken as the starting level: every level recorded
after it came out inverted, and `replay` played the signal back inverted.
The gated test sources never showed it: they only start once the recorder
is armed. Now record arms the wait first and stores the level *after* the
first edge in word 0 (replay starts from its inverse).

OLD_RECORD and OLD_REPLAY are the programs as they were shipped, kept here
to show the bug; the current ones must never invert, from any start phase.
"""

import asyncio

from pemu.asm import assemble
from pemu.bench import ModelBench
from pemu.more import program
from pemu.more.replay import SIG_IN, SIG_OUT, EdgeLog, play_cfg, rec_cfg

OLD_RECORD = """
.program record
    in pins, 16             ; word 0: the starting level
    mov y, ~time            ; S: the recording starts (as if an edge at S - 2)
.wrap_target
    wait any edge 0         ; an edge, seen at tick E
    mov x, y                ; E+1: X = ~(E' + 2), E' = the previous edge
    mov y, ~time            ; E+2: Y = ~(E + 2)
    mov x, x + time         ; E+3: X = E - E'
    in x, 16                ; push the interval
.wrap
"""

OLD_REPLAY = """
.program replay
    set y, 5
    mov y, ~y               ; Y = -6: this loop's own cost per edge
    pull                    ; word 0: the starting level
    out isr, 1              ; ISR bit 0 = the level
    mov pins, isr
.wrap_target
    pull                    ; 1  the next interval I
    mov x, osr              ; 2
    mov x, x + y            ; 3  X = I - 6
count:
    jmp x--, count          ;    I - 5 ticks
    mov isr, ~isr           ; 4
    mov pins, isr           ; 5  the edge (the pull above is tick 6 of the last)
.wrap
"""

PERIOD = [8, 9, 8, 13, 8, 11]           # a free-running pattern of half-periods (clocks)
# (v5 pipe: replay needs 8 ticks between edges, so the 7s this pattern had are 8s)


class Running:
    """A signal that is already going when the recorder starts: it toggles
    after PERIOD[k] clocks, round and round, and logs (clock, level)."""

    def __init__(self, bench):
        self.b, self.level, self.left, self.k, self.log = bench, 1, PERIOD[0], 0, []

    def step(self, wires):
        self.left -= 1
        if self.left == 0:
            self.level ^= 1
            self.log.append((self.b.cycles, self.level))
            self.k = (self.k + 1) % len(PERIOD)
            self.left = PERIOD[self.k]
        return self.level


async def _record_and_replay(rec, rep, phase):
    """Record 40 words of the running signal (started `phase` clocks into
    it), then replay them on SIG_OUT. Returns (words, the source's log,
    the replay's levels: its starting level, then after each edge)."""
    b = ModelBench()
    src = b.ui(Running(b), SIG_IN - 8)
    await b.run(200 + phase)
    await b.setup(0, rec, 0, rec_cfg())
    await b.dma(0, 0, 40, rx=True)
    await b.start(1)
    await b.run(600)
    await b.start(0)
    await b.dma(0, 40, 0)
    words = await b.ram_read(0, 40)
    log = b.monitor(EdgeLog(SIG_OUT, b))
    await b.setup(1, rep, 32, play_cfg())
    await b.dma(1, 0, 40)
    await b.run(1)
    await b.start(2)
    await b.run(800)
    return words, src.log, [v for _, v in log.log]


def _check(words, log, after_first):
    """(inverted?, intervals exact?) for a recording whose level after its
    first recorded edge is `after_first`: the recorded intervals are matched
    against the source's to find which source edge was recorded first."""
    src_iv = [b[0] - a[0] for a, b in zip(log, log[1:])]
    for k in range(len(src_iv)):
        if src_iv[k + 1:k + 13] == words[3:15]:
            return after_first != log[k][1], words[2:] == src_iv[k:k + len(words) - 2]
    raise AssertionError("recording does not match the signal")


def _replayed_ok(words, replayed, start):
    """The replay starts at `start` and toggles once per recorded edge."""
    levels = replayed[1:] if replayed[0] != start else replayed     # (pin before replay)
    return levels[:12] == [(start + k) % 2 for k in range(12)]


def test_old_record_and_replay_invert_a_running_signal():
    """As shipped: at some start phases the whole recording is inverted,
    and replay (which restores word 0 as the starting level) plays the
    signal back inverted."""
    rec, rep = assemble(OLD_RECORD, "record_old"), assemble(OLD_REPLAY, "replay_old")
    bad = []
    for phase in range(sum(PERIOD)):
        words, log, replayed = asyncio.run(_record_and_replay(rec, rep, phase))
        inverted, _ = _check(words, log, 1 - (words[0] & 1))
        if inverted:
            bad.append(phase)
            assert _replayed_ok(words, replayed, words[0] & 1)   # faithfully the wrong way
    assert bad, "expected the old programs to invert at some start phase"


def test_record_never_inverts():
    """The current record.pasm, started at every clock of the pattern:
    never inverted, every interval exact, and replay plays every level
    right."""
    rec, rep = program("record"), program("replay")
    for phase in range(sum(PERIOD)):
        words, log, replayed = asyncio.run(_record_and_replay(rec, rep, phase))
        inverted, exact = _check(words, log, words[0] & 1)
        assert not inverted and exact, phase
        assert _replayed_ok(words, replayed, 1 - (words[0] & 1)), (phase, replayed[:6])
