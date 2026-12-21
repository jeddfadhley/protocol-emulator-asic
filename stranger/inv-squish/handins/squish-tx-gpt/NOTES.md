# SQUISH transmitter

**Claimed grade — pass** for all messages of 1–16 bytes.

Engine 0 runs `squish.pasm`, **29 instructions** (assembled words 0–28).
No other engine is used. DATA is driven low before setup returns. It stays
at the level of the closing flip between messages, since either level is idle.

## Host and firmware

The host supplies the list length and one unchanged byte per word. For B
bytes it writes one RAM address, B+1 RAM words and one short DMA command,
or B+3 writes against a limit of B+4. It waits for one RX acknowledgement
before reusing the RAM. The length tells the engine how many raw values to
read. It is never transmitted. The host computes no symbols or timings.

The engine pulls the length into ISR, leaving OSR empty. Each byte pull
discards the upper eight bits, so the next eight one-bit OUTs give bits 7
through 0. DMA has the entire message in RAM before it starts. With only
channel 0 active and no concurrent host RAM traffic, the first byte follows
the length into the FIFO one clock later. Even the shortest symbol gives
40 clocks, far more than needed to refill a FIFO slot.

## Timing

At CLKDIV 0 each tick is one sample. Loopback and a one-pin MOV let the
engine invert DATA on every boundary, including the final one. Let Y be the
length in units minus 8 at the start of the symbol. Reference and snap
both start with Y = 4.

- The flip takes 19 ticks including delay. Copying Y takes one. The X loop
  takes 5(Y+1) and the wall test takes four, including a possibly cancelled
  SET. That leaves 11 ticks on every path to the next flip.
- A buffered bit takes 1 + 5 + 5 ticks, a new byte takes 3 + 3 + 5,
  a snap takes 1 + 10, and closing takes 3 + 8. The sum from flip to
  flip is 40 + 5Y, exactly five clocks per unit.
- The wall test maps Y = 8 to zero and also catches Y = 0. It runs before
  testing for another bit, so even a final wall forces a snap. Otherwise
  decrementing Y and adding the bit twice gives the required ±1 step.
- After the closing flip the engine spends 8 × 32 ticks in its idle loop
  before acknowledging. The host need not schedule the gap.

## Waveform checks

From the repository root, run `python3 -B stranger/squish-tx/check.py`.
It runs `stranger/kit/run_tx.py` with the default tail, takes the setup
boundary and total clock count from the runner, and extracts DATA flips
from bit 0 of each trace. It groups by the 250-clock rule, checks the
reference, spacing, wall transitions, final symbol, bit count and tail,
then reconstructs bytes from the signs of the steps and compares the
ordered messages. It additionally requires zero timing error and checks
all twelve flip offsets of the [240] example.

| Model run | Messages | DATA flips | Shortest gap (clocks) | Total clocks |
|---|---:|---:|---:|---:|
| Examples and directed cases | 11 | 718 | 274 | 145342 |
| Seeded data, lengths 1–16 | 16 | 1186 | 276 | 175083 |
| Full-length patterns and seeded data | 16 | 2288 | 288 | 240477 |
| Every byte from each possible byte-boundary length | 768 | 12192 | 273 | 996427 |

All four runs passed the host rule and decoded exactly, with at least
100263 samples of final idle. The last run tests each byte alone and after
0x54 or 0xAB. These start the tested byte at 12, 10 and 14 respectively.
An even number of data steps leaves an even length, and any wall has
already snapped back to 12 before the next byte.

I also ran 16 full-length messages on ModelBench with extra clocks around
each read and write to make each access last 220 clocks. The same trace
checks passed for 2360 flips in 328360 clocks. This tests slow host
accesses only. I did not run RTL or the hidden decoders.

## Manual feedback and decisions

- **Programming, Test bench** lists `start(mask)` but omits the optional
  `loopback` argument. I checked `sw/pemu/hostapi.py` and used
  `start(1, loopback=True)`. ISA §1 says this reads back the driven value
  on the next clock. I chose it so toggling never depends on pad feedback.
- **Programming, Test bench** gives 204 clocks per RTL access while the
  task estimates about 220. I chose packet RAM and DMA (ISA §3a) to keep
  that uncertainty outside the message. RX acknowledgement also avoids
  confusing a stall at the initial PULL with completion just after DMA starts.
- **ISA §§2.4, 2.5 and 3** required the most cross-checking. The OSR count
  tracks bits shifted out, a cancelled SET still takes time, and the final
  untaken decrement jump still takes its full delay. I counted that final
  iteration in both loops. No undocumented instruction behavior was needed.
