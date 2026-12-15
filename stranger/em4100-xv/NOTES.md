# EM4100 receiver

**Claimed grade — pass.** Engine 0 runs `receive.pasm`, 92 assembled
instructions in two pages. The other engines are unused. The receiver
listens on engine input 8 (`ui_in[0]`) and never writes pins or directions.

## How it works

The first falling edge after idle is the middle of the first header bit.
After a stop bit the line is already high, so the same rule also works
without a gap. The program requires eight more falling mid-bit edges.
A missing transition times out and starts a fresh header search. Counting
from this known start matters because the first payload bits can also be
ones.

At each subsequent mid-bit edge the pin holds the complement of the bit.
`IN` shifts the four bits of each nibble into ISR, MSB first. Inverting Y
on every logical one, including row parity, makes its sign bit indicate
bad parity. Y otherwise holds the row countdown. The program records an
error in flag 0, restores Y if necessary and still consumes the whole frame.

For column parity the CRC polynomial is 0x1000. Each input bit rotates
the top four bits one place and XORs the input into the vacated position.
Four steps therefore XOR in one nibble. The ten payload nibbles and the
column nibble are all complemented, so an initial 0xF000 cancels the odd
number of inversions. The final CRC must be zero. Row parity bits never
enter the CRC.

The program saves the customer byte in CRC_X using two swaps, the high
data word in OSR and the low word in Y. It inverts each field when saving
it. Only a rising stop edge and both parity checks passing allow the three
pushes. RX DMA drains them into packet RAM. The 12 frames need 36 of the
127 configured transfers. After playback the host reads the DMA address
as the word count, reads RAM and joins the two data words. It uses no pin
reads, timing measurements or expected message count.

## Timing argument

I treated the carrier periods as authoritative where the microsecond
values are rounded. Within a frame the largest half-bit interval is
(32 + 2 + 2) × 500 = 18,000 clocks. The shortest and longest full-bit
intervals are bounded by (64 − 2 − 2) × 50 MHz / 150 kHz = 20,000 clocks
and (64 + 2 + 2) × 500 = 34,000 clocks. The two allowances are pulse
distortion and the difference between two edge jitters.

With CLKDIV 19, a tick is 20 clocks. Each delay loop costs 31 × 30 ticks,
including its last jump. From a completed mid-bit wait to the first
evaluation of the next any-edge wait, the instruction paths take these
numbers of ticks.

| Path | Ticks |
| --- | ---: |
| First header bit to second | 954 |
| Other adjacent header bits | 955 |
| Last header bit to first payload bit | 951 |
| Within a row, up to and including the parity edge | 955 |
| Row parity to next row | 957 or 960 |
| Last row parity to first column | 959 |
| Between columns or last column to stop | 955 |

Thus the wait arms 19,020–19,200 clocks after detection. The two-flop
synchronizer adds a common delay and the divider phase adds at most 19
clocks of uncertainty. Even with clock rounding this is past every
boundary transition and before the next mid-bit edge. The data and
parity samples are within two more ticks of detection. Timing starts
afresh at each bit, with no accumulated drift.

TIMEOUT 1100 allows a further 22,000 clocks. This covers the longest
full bit, but a cut header times out about 41,000 clocks after its last
fall, before even the shortest idle of 50,000 clocks has elapsed. After
a stop the program returns to the initial level waits within 400 clocks.
That leaves plenty of time even if the carrier changes between frames.

## Checks

I generated Manchester half levels independently in `generate.py`, shifting
falling edges for duty distortion and applying jitter only to real edges.
The extreme cases put opposite jitter signs on rising and falling edges
to stretch one polarity and shrink the other. The mixed set includes
both carrier limits, intermediate frequencies, fractional edge times,
random jitter, both duty limits, gapless rate changes, all cut lengths
from 1 to 8 and idle durations from 1 to 4 ms. Payloads include zero,
all ones, the task example, alternating patterns and seeded random values.

Run from the repository root with the following commands.

```sh
python3 stranger/em4100/generate.py pair
python3 stranger/kit/run_receive.py em4100 stranger/em4100/pair.txt stranger/em4100/pair.json
python3 stranger/em4100/generate.py mixed
python3 stranger/kit/run_receive.py em4100 stranger/em4100/mixed.txt stranger/em4100/mixed.json --slow 220
PYTHONPATH=sw python3 stranger/em4100/check_engine.py
```

The normal host runner returned the exact two gapless frames at 100 then
150 kHz, with 7 reads, 1 write and all rules satisfied. The mixed run
with 220 extra clocks per host access returned all 12 messages exactly
in order, with 37 of 496 reads and 1 of 124 writes. The runner reported
22,752,949 clocks and all rules satisfied. I also checked the delay table
above by tracing the wait instructions on the mixed signal.

The supplemental test calls the reference model's Engine.execute directly,
skips delay ticks and repeated stalled waits, and checks each pushed word.
It omits the host, DMA and synchronizer. All 20 divider phases passed for
the mixed, all-fast, all-slow and error cases. The error case accepted 8
valid frames and dropped 4 frames with a bad first or last row parity,
column parity or stop bit. A further sweep passed at every integer kHz
from 100 to 150, one phase per rate, with 12 frames at each rate including
an immediate repeat. I had no RTL or hidden test here.

## Manual feedback and decisions

- In programming.md, “Tips”, the suggestion to restart an any-edge wait
  after a fixed delay was useful. The tricky part was that the first
  evaluation only arms it (isa.md §3, “WAIT sources”). I chose the delay
  from the two worst interval bounds. The Manchester decoder in §2.6
  has a fixed phase increment and the task permits a new rate per frame.
  The edge wait avoids choosing or updating that increment.
- In isa.md §2.3, “CRC unit”, I relied on H holding when CRC32 is clear
  and on the swap instruction still exchanging both halves in this mode.
  This lets one engine buffer a full frame until validation. The awkward
  part was accounting for the polarity of the eleventh nibble.
- The “Host side” example in programming.md shows register writes but
  does not describe the async bench helpers. I checked `sw/pemu/hostapi.py`
  for the argument order and the return value of `dma_state`. I used the
  short DMA form from isa.md §3a because the whole run fits without wrap.
- I assumed the specified idle start and cuts only during a repeated
  header. The receiver does not attempt to find a frame starting partway
  through arbitrary traffic. I allowed different payloads and rates even
  across gapless boundaries.
