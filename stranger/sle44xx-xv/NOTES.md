# SLE 4432/4442 command receiver

**Claimed grade — pass.** `receive.pasm` assembles to **12 instructions**
on engine 0 (one page, wrap 0 through 11). No output instruction, side-set
or output enable is used. The host only reads the captured words, splits a
word into two bytes and names the fields.

## Framing and timing

The engine waits for a falling I/O edge and tests CLK on the next tick.
Only START has that edge with CLK high. It leaves the START high phase,
then uses a low wait followed by a high wait for each of the next 24
rising edges. The extra low/high pair after the bits finds the STOP clock.
Waiting for I/O high there rearms the search. This assumes valid traffic
as specified in TASK.md. It does not validate malformed frames.

I decided to ignore RST. Reset, the answer, card data and processing have
no START, and a break takes place with CLK low. This also makes the exact
number of processing clocks, the length of an aborted read and the timing
of I/O release at a break irrelevant. I treated START as having its own
high phase because control bit 0 is sampled at the following rise.

At CLKDIV 0 a tick is 20 ns. Both inputs have the same two-clock delay
(ISA §1). These bounds apply across the timing range, including jitter.

- START leaves at least 200 ticks of high CLK. Testing CLK one tick after
  the fall and reaching the low wait four ticks after it both fit.
- Card data changes 10–125 ticks after CLK falls. CLK stays low for at
  least 450 ticks. The next-tick test therefore rejects card falls, and
  the three ticks to rearm on rejection fit well before any START.
- Each `in` samples one tick after the synchronized CLK rise. Reader data
  has already been stable for at least 50 ticks and remains stable through
  the high phase (at least 450 ticks). Even on the last bit, the next low
  wait is reached within four ticks of the rise. STOP goes high on I/O
  at least 200 ticks before CLK falls, so the edge wait rearms in time.
- No timeout or period estimate is involved. Long phases, arbitrary reply
  bytes, long idle and TIME wrapping cannot accumulate sampling error.

Right shifts put each new bit at bit 15. After 16 LSB-first bits the
first autopush holds `(address << 8) | control`. After eight more bits,
`in null, 8` shifts data down to bits 7–0 and triggers the second autopush.
RX DMA drains each word the following clock. No other RAM user is active
during capture. The short DMA channel starts at zero with a limit of 126
words, so its next address is the actual word count with no wrap. The
12 commands consume 24 words. The host waits out playback and reads that
address and the packet RAM, with no dependency on SPI service time while
listening.

## Manual feedback and decisions

- In Programming Chronium, “Instructions”, the two pin numbering schemes
  were easy to mix up. ISA §1 and §3 “WAIT sources” clarified that
  ui_in[1] is absolute GPIO 9, while `edge 0` uses IN_BASE, set to 10 for
  ui_in[2]. JMP_PIN is absolute. The edge wait must see high itself before
  the fall, which is why the program returns to it during STOP.
- ISA §2.4 describes right shift and autopush separately. A worked example
  of an eight-bit field in a 16-bit ISR would have helped with alignment.
  I chose zero padding to finish the last word on the chip.
- Programming Chronium, “Host side”, shows register writes but I did not
  find an async bench example for DMA readback there. I checked the
  signatures in `sw/pemu/hostapi.py` against ISA §3a. I used
  `info["clocks"]` as the whole wait because `stranger/kit/rxcommon.py`
  includes the 2,000-clock lead in it.

## Checks

I used `make_signal.py` (seed 4442) and `stranger/kit/run_receive.py` on
the reference model. All seven runs returned exactly 12/12 in order,
with rules OK, 25 of 400 allowed reads and 1 of 100 allowed writes per
run. I did not run RTL. The slow host option is the runner's SPI proxy.

| Profile | CLK high / low in 20 ns clocks | Extra idle | Host | Idle after processing measured from |
| --- | --- | --- | --- | --- |
| fast | 450 / 550 | 0 | normal | I/O release |
| fast | 450 / 550 | 0 | --slow 220 | CLK fall |
| full | 550 / 450 | 0 | --slow 220 | I/O release |
| jitter | 500 / 550, independent ±2% | 500 µs | --slow 220 | I/O release |
| jitter | 500 / 550, independent ±2% | 500 µs | normal | CLK fall |
| slow | 6693 / 450 | 500 µs | --slow 220 | I/O release |
| long_low | 450 / 6693 | 500 µs | normal | CLK fall |

The periods span 1,000 to 7,143 clocks (50 kHz to approximately 7 kHz,
rounded to the nearest clock). For processing I tried both interpretations
of when idle starts. Measuring from release extends the gap from the last
fall by the card delay, up to 2.5 µs beyond the nominal gap. I also tested
from the fall itself to cover the shortest legal gap.

I generated the reset and A2 13 10 91 answer, reader changes 1 µs from
either end of low, START and STOP 4 µs from either end of high, and card
delays at 0.2 and 2.5 µs. The mixed sessions include all seven controls,
5 and 50 µs breaks, reads to the end of memory, 32-bit replies and
2/124/255 processing clocks. `full` reads all 256 bytes starting at zero.
`jitter` shuffles the commands and varies field values. `long_low` starts
with four identical commands and then steps a single set bit through
address and data in opposite directions.

For example, from the repository root, reproduce the full read with

```sh
p=stranger/sle44xx
python3 "$p/make_signal.py" full --idle-from-release
python3 stranger/kit/run_receive.py sle44xx "$p/full.txt" "$p/full.json" --slow 220
```

Use the profile name in all three places. Omit `--idle-from-release` for
the CLK fall rows and `--slow 220` for normal host timing.
