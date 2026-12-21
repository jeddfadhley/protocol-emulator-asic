# Design notes for g01 and g02

Both briefs fit the envelope as written. I kept the planned data layouts,
checks and nominal durations. The comparisons below use EXCLUDED.md and
my existing knowledge. I had only the briefs for earlier inventions, so
I cannot rule out an overlap in an unpublished detail.

## g01 — Pocket Argument

SPI mode 0 is the nearest clocking convention. Both sample on a rising
clock from idle low. Here there is no select wire, and DATA changes at
the cell boundary, halfway through the low phase of a running clock.
Microwire also carries opcodes and operands on a clocked serial link.
Here the receiver must alternate reading opcode bits and acting on them
before it knows the opcode. Each set bit consumes the next position of
a circular argument. That makes the first four slots literal, later
slots comparisons, and an unfinished rotation a reason to send a tail
only if some bits have never appeared.

CAN and HDLC stuffing also insert bits into a stream. Their insertions
depend on runs and serve wire framing or synchronization. These slots
carry the operand itself, with no reserved delimiter or run constraint.
The earlier clocking and unusual-check briefs differ too. The clock
period never changes with content and the parity rule is ordinary XOR.

I chose CLK first in wire order and a fall at 3 us to give a symmetric
clock around the specified rise at 1 us. Setting DATA at the start of
each cell gives at least 45 ticks (900 ns) to the sampling edge even at
the fastest rate with opposite jitter. The shortest CLK run is 94 ticks
and successive DATA edges are at least 192 ticks apart.

The final zero cell has a silent last microsecond. A leading zero also
delays the first observable edge by a microsecond. I included both in
the measured gap where applicable so neither can consume the idle budget.
The longest message is 17 cells or 68 us before idle at nominal timing.

Each test covers all 16 arguments and all nine opcode weights. It includes
a last-bit insertion, four insertions ending at the last opcode bit, and
full replays of both uniform and mixed arguments. One faulty sender flips
the first replay before computing parity, isolating the wrap check. The
others add a clocked stop, generate odd parity or delay the clock rise.

## g02 — Change Portrait

RC-5 and DALI use Manchester signalling. RC-5 has a toggle bit and fixed
address and command fields. A DALI forward frame carries address and
data fields. Here the initial three-high run and the stop bracket a
variable number of Manchester bits. The useful distinction is in the
two maps and their relationship to the remaining field.

A change mask plus a snapshot would also describe the transitions.
Instead, each switch contributes its minimum and maximum state in
separate passes. These determine every constant state and select exactly
which switches need an earlier-state bit. The pair 10 is impossible,
and a reversed transition preserves both maps while flipping the
corresponding direction bit. The earlier run-length and new line-code
briefs address physical coding. This design uses ordinary Manchester
with a data-dependent layout above it.

I chose 1 for low-high so the specified stop is an ordinary encoded 1.
The final high guarantees an observable return to idle. Allowing the
last start half to merge with the first data half avoids a special
boundary edge. The shortest run is 94 ticks. Even four changes require
only 32 halves or 64 us before idle at nominal timing.

Tests include all tail lengths, constant and complementary snapshots,
and every isolated switch changing both ways. A faulty sender forces
the top AND and OR outputs to 1 and 0, generating a consistent tail
length and parity for the damaged maps. Others reverse the stop, shorten
the start or generate odd parity.

## Shared decisions

- The briefs left ordering and JSON open. I used named integer fields to
  preserve the role of each value and descending bit weights throughout.
- I chose the envelope minima of 2% duration variation and 40 ns edge
  jitter. One multiplier applies throughout a capture. For any candidate
  multiplier, each edge permits an interval of burst origins extending
  two ticks either side of observed time minus scaled nominal offset.
  These intervals share a point exactly when every pair overlaps. This
  yields the four-tick allowance in the specs and prevents drift that
  could pass a sequence of independent pulse-width tests.
- I treated 40 us as a nominal minimum because the sender may have
  nothing more to say. Gaps use a separate lower bound at the same
  rate with four ticks of endpoint allowance, including at capture end.
  Burst origins are otherwise independent. A 1000-tick split is longer
  than any internal idle run and shorter than the smallest legal gap.
- The receiver needs one initial idle sample to observe the first edge.
  The reference senders provide 1200 ticks before the first nominal
  burst and always include the last idle. Random signals draw a shared
  multiplier in steps of 0.0001, each edge uniformly among legal sample
  indices and 0 through 500 additional idle ticks per gap. The two rate
  extremes use alternating opposite jitter limits and no extra idle.
  Even 16 maximum-length bursts with those extra pauses fit in 98,000
  samples including the initial padding.
- A malformed capture has one failure result. The receivers stop at the
  first detected error and discard all messages. Damage that leaves a
  complete legal signal, such as removing an entire final burst while
  retaining enough idle, is indistinguishable from that signal.
