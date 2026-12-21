# SKEW-PAIR transmitter

Claimed grade **pass** for N from 0 through 15 and arbitrary byte values.

| Engine | Program | Words | Function |
| --- | --- | ---: | --- |
| 0 | feed.pasm | 32 | Count, serialize, group, append check, pad |
| 1 | crc.pasm | 25 | CRC-8 |
| 2 | wires.pasm | 31 | Announce, lead and lag edges, spacing |
| | Total | 88 | |

All three programs start at 0 and are loaded once. They fit the three
memories here. They would exceed a single shared 32-word block.

## Host and connections

I treated the list length as the value N. The host writes one unshifted
word for N and one per data integer, using N + 1 of the allowed N + 4
writes. Engine 0 selects the four bits of N to transmit. The host never
builds a bit stream or computes the check, cells, padding or timing.
The finish call polls engine 0 for an empty TX FIFO and a stall at the
initial pull, using zero writes. That pull is reached after engine 2
acknowledges the final pair.

I chose U = 128 clocks to allow eight ticks per unit with CLKDIV = 15 on
engine 2. Engines 0 and 1 run every clock. Setup sets A and B high before
enabling their drivers. I used the other outputs for loopback because
TASK.md judges only 0 and 1. These signals can also appear externally.

* Pins 2 through 9 carry the running check, low bit first in pin order.
* Pin 10 carries the next serial bit to the CRC engine and back to the
  feeder's ISR. After three bits, pins 12 through 10 hold the cell, MSB to
  LSB. Pin 13 marks the cell containing the final check bit. Pin 14 selects
  the check phase.
* Flag 0 strobes the CRC engine. Flag 1 starts the announce. Flag 2 releases
  the cell bus after the wire engine has sampled it. Flag 3 releases the
  feeder at the end of the final pair.

## Check and framing

The unavailable feature I would have used is the CRC unit (ISA 2.3).
Instead engine 1 compares the previous CRC top bit with each incoming bit.
Equality shifts in zero. For inequality the engine rebuilds the shifted
byte from the old bits 6..5, complemented 4..3, unchanged 2..0 and a one.
This implements XOR with 0x31 using only shifts, inversion and a branch.

N is a byte for the CRC, so its high four bits are always zero. The
firmware seed 0xDE is 0xFF after those four fixed zero steps (CF, AF, 6F,
DE). Every variable bit is processed on chip. From a strobe to publishing
the result takes at most 18 clocks, inside the feeder's 24-clock instruction.
Engine 0 captures the check before sending any of its bits. Strobes during
the check phase restore the seed for the next message.

The feeder copies the check through Y to zero the unused bits. Extra OUTs
after the eighth bit therefore supply zeros to finish the cell. Engine 2
tests for end only after a rising cell. If the marked cell was falling,
the feeder supplies a whole zero cell and clears its extra acknowledgement
at the end. This rounds to the smallest multiple of six bits.

## Timing argument

The announce uses three intervals of 32 ticks. From B rising to the first
lead takes 32 + 8 + 8 ticks. For subsequent cells let d be the low two
bits of the cell, so L = 1 + d.

* The wire engine samples the bus and chooses the lead in eight ticks on
  either polarity. A high before the lead selects the falling path.
* Both lead paths take seven ticks to the lag loop. That loop costs
  8d + 1 ticks, so the lag is exactly 8(1 + d) ticks after the lead.
* From the lag to the next lead, the pin write and three OUTs take five
  ticks, the complementary loop takes 8(3 - d) + 1, the pair test takes
  two and the next lead setup takes eight. The sum is 8(5 - d), so all
  leads are 48 ticks apart.
* After the final lag the shortest path takes eight ticks to the flag 3
  instruction. That instruction and the next start wait each take at least
  32 ticks. Thus even queued messages have at least 72 ticks (1152 clocks)
  of idle.

Engine 2 samples on a fixed schedule. The feeder has 44 ticks (704 clocks)
after the release of a cell to build the next, enough for three serial
steps and a byte boundary. With continuous host service the first data
word has the announce to arrive, and subsequent bytes take at least two
cell periods (1536 clocks) between pulls. The four-word FIFO and status
polling cover the stated SPI access times. An arbitrarily long host pause
mid-message could starve this design.

## Verification

Run from the repository root. The first three use pio_check.py around
run_tx.py with its default tail. The last two use ModelBench with each
access padded to the indicated clock count to exercise slow FIFO service.

```sh
python3 stranger/f11b/check.py
python3 stranger/f11b/check.py --suite short
python3 stranger/f11b/check.py --suite max
PYTHONPATH=sw python3 stranger/f11b/check.py --slow 204
PYTHONPATH=sw python3 stranger/f11b/check.py --slow 220 --suite max
```

The checker masks the trace to A and B at setup return, checks for idle,
and constructs expected edges directly from TASK.md. It checks the CRC
routine against 0xF7 and the worked example's cells, uses full bytes for
CRC input and pads the wire bits to a multiple of six. It compares every
edge's time and resulting level exactly relative to the first fall of each
message, checks inter-message gaps, and rejects extra edges. No jitter
allowance was needed.

The length sweep matched 852 edges, including all eight values in both
polarities. The short suite with repeated empty messages matched 240 edges.
Sixteen maximum-length messages matched 1472 edges in 691734 clocks
including the tail. All three runs reported host rule OK and PLAIN-PIO
RULE OK. The 204-clock length sweep and 220-clock maximum suite matched
the same edges, with 480232 and 720456 total clocks respectively. The
smallest gap observed was 1152 clocks. These are model tests. I did not
run RTL or the hidden decoders.

## Manual feedback and decisions

* ISA 1, Loopback mode, and ISA 3, Sources and Pin writes, were the
  hardest parts to combine. A small worked inter-engine bus example
  showing both rotation and the next-clock read would help. I used
  IN_BASE 10 so pin 10 is bit 0 and pins 9..2 are bits 15..8. I enabled
  OE on all eight uio pins because released ones read high in loopback.
* Programming, Test bench, describes start(mask) as simultaneous. ISA 4
  lists a separate CTRL2 enable, and sw/pemu/host.py start_writes enables
  engine 2 with a second write. I used flags for startup and assumed no
  common first tick. The loopback keyword is available in the host API.
* The same section lists 204 clocks per RTL access, while TASK.md says
  about 220. I tested both rates. ISA 2.4 and 3 were explicit enough to
  rely on zero-filled exhausted OUTs and flag auto-clear on a positive wait.
