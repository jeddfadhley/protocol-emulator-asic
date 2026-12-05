"""DALI (IEC 62386): the lighting-control bus of office and building
lighting. The chip is the controller; LED drivers ("control gear") listen
and answer.

The bus is two wires that sit at a high voltage when idle; anyone talking
pulls it low. Bits are Manchester coded at 1200 baud: each bit is two
halves of Te = 416.7 microseconds, and a 1 is low-then-high, a 0
high-then-low, so there is always an edge in the middle of a bit. The
controller sends 16-bit forward frames (a start bit, an address byte and a
command byte); a gear that is asked a question (a "query") answers 7 to 22
Te later with an 8-bit backward frame in the same coding. A query whose
answer is "no" gets no answer at all, so silence is a normal result.

The chip (sw/programs/dali.pasm) sends the forward frame the host gives it,
listens for a backward frame and pushes one word: the byte it received,
"no answer", or "broken frame".

The gear model below decodes forward frames from the wire by sampling both
halves of every bit and checks that every edge lies on the Te grid (to one
clock) and that the stop condition and the gaps between frames are kept.
It implements a few real commands: direct arc power (set the level), OFF,
RECALL MAX LEVEL, QUERY STATUS, QUERY CONTROL GEAR PRESENT and QUERY
ACTUAL LEVEL. Its answers can be sent with a slow or fast clock, late or
early, or cut short.
"""

from ..host import EngineConfig
from ..periph import bit as wire_bit
from . import program

DALI_PIN = 1                # uio[1], open drain
REAL_CLKDIV = 1301          # Te = 16 ticks = 20832 clocks = 416.64 us at 50 MHz
DALI_DIV = 3                # the scenarios: Te = 64 clocks (325x faster than real)
DALI_TE = 16 * (DALI_DIV + 1)

# commands (IEC 62386-102), sent with the selector bit S = 1
OFF = 0x00
RECALL_MAX_LEVEL = 0x05
QUERY_STATUS = 0x90
QUERY_CONTROL_GEAR_PRESENT = 0x91
QUERY_ACTUAL_LEVEL = 0xA0
BROADCAST = 0x7F            # "short address" that selects every gear


def forward(address, value, command=True):
    """TX word: short address 0-63 (or BROADCAST); command (S = 1) or
    direct arc power level (S = 0)."""
    return ((address & 0x7F) << 1 | int(command)) << 8 | value


def backward(word):
    """Decode the chip's RX word: a byte, None (no answer) or 'error'."""
    if word == 0:
        return None
    if word == 0xFFFF:
        return "error"
    assert word >> 8 == 1, hex(word)
    return word & 0xFF


class DaliGear:
    """One control gear (an LED driver) on an open-drain GPIO. `te` is the
    nominal half bit in clocks. `answer_te` (7-22) is when its backward
    frames start, in Te after the forward frame's stop condition;
    `te_scale` stretches its own half bits; `truncate` sends only that many
    bits of the next backward frame (start bit included); `hold_low_te`
    keeps the bus low for that many Te after it (a faulty gear)."""

    def __init__(self, pin, te, address, level=0, answer_te=9, te_scale=1.0):
        self.pin, self.te, self.address, self.level = pin, te, address, level
        self.answer_te, self.te_scale, self.truncate = answer_te, te_scale, None
        self.hold_low_te = 0                   # stay low this long after the next backward frame
        self.log, self.answers, self.errors = [], [], []
        self.t = 0
        self._gen = self._run()
        self._drive = next(self._gen)

    def step(self, wires):
        self._drive = self._gen.send(wire_bit(wires, self.pin))
        self.t += 1
        return self._drive << self.pin

    # `v = yield d`: pull the bus low (d = 1) for this clock; v is the bus
    # on the next clock, at time self.t.

    def _run(self):
        te = self.te
        last_end = None                        # end of the last frame on the bus
        v = yield 0
        while True:
            while v:
                v = yield 0
            t0 = self.t                        # a forward frame's start bit begins
            if last_end is not None and t0 - last_end < 22 * te:
                self.errors.append(f"forward frame {(t0 - last_end) / te:.1f} Te after the last frame")
            levels = [v]
            for _ in range(38 * te - 1):       # 17 bits and the 4 Te stop condition
                v = yield 0
                levels.append(v)
            last_end = t0 + 34 * te
            value = self._decode(levels, t0)
            if value is None:
                continue
            self.log.append(value)
            answer = self._command(value >> 8, value & 0xFF)
            if answer is None:
                continue
            assert 7 <= self.answer_te <= 22, self.answer_te
            for _ in range(self.answer_te * te):
                v = yield 0
                if not v:
                    self.errors.append(f"bus low before the backward frame, t={self.t}")
            bits = [1] + [(answer >> (7 - i)) & 1 for i in range(8)]
            if self.truncate:
                bits, self.truncate = bits[:self.truncate], None
            half = round(te * self.te_scale)
            for b in bits:
                for low in (b, 1 - b):         # a 1 is low then high
                    for _ in range(half):
                        v = yield low
                        if not low and not v:
                            self.errors.append(f"bus held low during the backward frame, t={self.t}")
            for _ in range(self.hold_low_te * te):
                v = yield 1
            self.hold_low_te = 0
            v = yield 0                        # release
            self.answers.append(answer)
            last_end = self.t

    def _decode(self, lv, t0):
        te = self.te
        for i in range(1, len(lv)):
            if lv[i] != lv[i - 1]:
                k = round(i / te)
                if abs(i - k * te) > 1:
                    self.errors.append(f"edge {i} clocks into the frame: not on the Te grid ({te})")
                    return None
                if k > 34:
                    self.errors.append(f"bus low during the stop condition, t={t0 + i}")
                    return None
        bits = []
        for k in range(17):
            first, second = lv[(4 * k + 1) * te // 2], lv[(4 * k + 3) * te // 2]
            if first == second:
                self.errors.append(f"bit {k}: no mid-bit transition, t={t0}")
                return None
            bits.append(second)                # a 1 ends high
        if bits[0] != 1:
            self.errors.append("start bit is not 1")
            return None
        return sum(b << (15 - i) for i, b in enumerate(bits[1:]))

    def _command(self, addr, cmd):
        if addr in (0xFE, 0xFF):
            pass                               # broadcast
        elif addr & 0x80 == 0:
            if addr >> 1 != self.address:
                return None
        else:
            return None                        # group addresses and special commands: not modelled
        if not addr & 1:                       # direct arc power control
            if cmd != 0xFF:                    # 0xFF = MASK: no change
                self.level = cmd
            return None
        if cmd == OFF:
            self.level = 0
        elif cmd == RECALL_MAX_LEVEL:
            self.level = 254
        elif cmd == QUERY_STATUS:
            return int(self.level > 0) << 2    # bit 2: lamp arc power on
        elif cmd == QUERY_CONTROL_GEAR_PRESENT:
            return 0xFF                        # YES
        elif cmd == QUERY_ACTUAL_LEVEL:
            return self.level
        return None


# ----- scenarios -----

def dali_cfg(div=DALI_DIV):
    return EngineConfig(clkdiv=div, out_base=DALI_PIN, set_base=DALI_PIN, in_base=DALI_PIN,
                        jmp_pin=DALI_PIN, set_count=1, timeout=20)


async def dali_setup(b, gear, div=DALI_DIV):
    b.gpio(gear)
    await b.setup(0, program("dali"), 0, dali_cfg(div))
    await b.start(1)


async def transact(b, word, polls=100_000):
    await b.push(0, word)
    return backward((await b.drain(0, 1, polls))[0])


async def dali(b, div=DALI_DIV):
    """Set a gear's level, query it back, ask about status and presence, a
    query to an address with no gear (no answer), and a level of 0 (a real
    answer 0x00, not "no answer"). `div`: CLKDIV, DALI_DIV (fast) or
    REAL_CLKDIV (real time at 50 MHz)."""
    polls = 100_000 * (div + 1) // (DALI_DIV + 1)
    gear = DaliGear(DALI_PIN, 16 * (div + 1), address=3)
    await dali_setup(b, gear, div)
    steps = [(forward(3, 0x8C, command=False), None),          # direct arc power: no answer
             (forward(3, QUERY_ACTUAL_LEVEL), 0x8C),
             (forward(3, QUERY_STATUS), 0x04),
             (forward(BROADCAST, QUERY_CONTROL_GEAR_PRESENT), 0xFF),
             (forward(5, QUERY_ACTUAL_LEVEL), None),            # nobody at address 5
             (forward(3, OFF), None),
             (forward(3, QUERY_ACTUAL_LEVEL), 0x00),
             (forward(3, RECALL_MAX_LEVEL), None),
             (forward(3, QUERY_ACTUAL_LEVEL), 0xFE)]
    for word, expect in steps:
        got = await transact(b, word, polls)
        assert got == expect, (hex(word), got, expect)
    assert gear.log == [w for w, _ in steps], [hex(w) for w in gear.log]
    assert gear.answers == [0x8C, 0x04, 0xFF, 0x00, 0xFE], gear.answers
    assert not gear.errors, gear.errors


async def dali_tolerance(b):
    """Backward frames from a gear whose clock is 10% slow and answers as
    late as allowed (22 Te), then 10% fast and as early as allowed (7 Te)."""
    gear = DaliGear(DALI_PIN, DALI_TE, address=12, level=0x5A)
    await dali_setup(b, gear)
    for scale, delay, level in [(1.1, 22, 0x5A), (0.9, 7, 0xA5), (1.0, 15, 0x01)]:
        gear.te_scale, gear.answer_te = scale, delay
        assert await transact(b, forward(12, level, command=False)) is None
        got = await transact(b, forward(12, QUERY_ACTUAL_LEVEL))
        assert got == level, (scale, delay, got, level)
    assert not gear.errors, gear.errors


async def dali_broken_answer(b):
    """A backward frame that stops after 4 bits (as when the gear is
    disturbed) is reported as broken, not as a byte; the next query works.
    So are a frame missing its last bit, and a frame after which the bus
    stays low (no stop condition)."""
    gear = DaliGear(DALI_PIN, DALI_TE, address=0, level=0x33)
    await dali_setup(b, gear)
    gear.truncate = 4
    assert await transact(b, forward(0, QUERY_ACTUAL_LEVEL)) == "error"
    assert await transact(b, forward(0, QUERY_ACTUAL_LEVEL)) == 0x33
    gear.truncate = 9 - 1                       # last data bit missing
    assert await transact(b, forward(0, QUERY_ACTUAL_LEVEL)) == "error"
    gear.hold_low_te = 2
    assert await transact(b, forward(0, QUERY_ACTUAL_LEVEL)) == "error"
    assert await transact(b, forward(0, QUERY_ACTUAL_LEVEL)) == 0x33
    assert not gear.errors, gear.errors


SCENARIOS = [dali, dali_tolerance, dali_broken_answer]
