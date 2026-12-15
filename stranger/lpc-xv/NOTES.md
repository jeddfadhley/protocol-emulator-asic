# LPC target read monitor

**Claimed grade — pass.** `lpc.pasm` assembles to 29 instructions on engine 0.
Engines 1 and 2 are unused. The receiver never writes pins or directions.

## What the firmware delivers

The engine emits three 16-bit words per read, in order.

1. High address word. For I/O the engine pushes the cleared ISR, giving zero.
2. Low address word. Each address word is assembled most significant nibble
   first by left shifts with autopush at 16 bits.
3. Cycle code in the upper byte (0 for I/O, 4 for memory) and the returned
   byte in the lower byte. The engine saves the first data nibble in Y,
   shifts in the second, then appends the low four bits of Y.

I assumed the valid cycles in TASK.md. LAD2 alone distinguishes the two
allowed codes. The firmware counts through two TAR clocks and one ready
SYNC. It does not validate the START, TAR or SYNC nibbles or handle waits,
aborts or other cycle types.

RX DMA drains the FIFO into packet RAM starting at word zero. The 128-word
window holds all 36 words. No other channel or host access competes for
RAM during capture. The host waits for playback plus eight clocks, checks
the DMA count, reads the words, joins address halves, splits the final
word and maps the code to its cycle name. This takes 37 reads and one
write during receive, within even the all-I/O limits of 448 and 112.

## Timing argument

All times here are in 20 ns engine ticks, with CLKDIV zero. The two input
synchronizer stages delay LCLK, LAD and LFRAME# together (ISA §1).

- Waiting for LFRAME# low and then high handles either START length. The
  release is during the high phase of the last START. The next instruction
  starts watching LCLK by the falling edge, so the next rise is CYCTYPE+DIR.
  Testing LFRAME# one tick after each rise would risk seeing the next level.
- If a synchronized rise is at tick R, the edge wait finishes at R.
  The branch on LAD2 or the LAD read occurs at R+1, still inside the
  shortest high phase. The earliest LAD change is R+2.
- The longest path to the next edge wait takes two intervening instructions,
  including any branch, push or loop step. The wait starts by R+3. Even
  with two ticks high and two low, it sees low before the rise at R+4.
  If high lasts longer, it can simply wait through the fall. This argument
  applies independently to each period. Autopush takes no extra tick and
  DMA can drain each word on the following tick.
- After the last data rise the receiver is waiting for LFRAME# low again
  at R+5. Even with no idle clocks, the two trailing TAR rises put the
  earliest next assertion at R+9.

## Checks

All 130 reference-model runs returned the exact ordered list and reported
rules OK (1,560 message comparisons across 92 distinct signals). Of these
runs, 38 used `--slow 220` to approximate SPI latency. I did not run RTL.

Run `python3 stranger/lpc/check.py` from the repository root. It generates
signals and expected messages from TASK.md and calls
`stranger/kit/run_receive.py` for each comparison. Each signal starts with
1,200 stopped clocks and has 12 reads. The generator chooses the values at
successive rising edges, changing LFRAME# during the preceding high phase
and LAD during the preceding low phase, including the fall itself.

- Both specified corners with all I/O, all memory and alternating reads,
  each with normal host timing and `--slow 220`. The fast corner uses
  40/40 ns, earliest changes, one START clock and zero gaps. The slow
  corner uses 80/80 ns, latest changes, two START clocks and six idle
  clocks between reads. Payloads include zero and maximum addresses,
  ordered nibbles, 0x00, 0xff, 0xa5 and 0x5a.
- All 54 fixed combinations of high and low widths (2–4 ticks each),
  frame offset (1 through high minus 1) and LAD offset (0 through low
  minus 1), with varying START lengths and gaps. Across this sweep both
  cycle types carry every byte value.
- 32 seeded mixed bursts with timing chosen independently per clock,
  both normal and slow host access. These exercise changes of duty cycle
  and period within a single address or byte.

## Manual feedback and decisions

The tight point was rearming a rising-edge wait. ISA §3, “WAIT sources”,
specifies that a directional wait must see both levels during that wait.
The explicit first-evaluation example covers only any-edge waits. I took
a low on the first evaluation of `wait 1 edge 7` to arm it immediately.
The 40/40 ns case depends on this at R+3 and confirms it on the model.
A four-tick example in programming.md, “Tips”, would help here.

ISA §3a describes the RAM and DMA registers. I used the async bench
helpers in `sw/pemu/hostapi.py` because programming.md, “Host side”,
shows register writes and a synchronous model loop without the async
equivalents. The runner glue includes the initial 2,000 clocks in
`info["clocks"]`, so I waited that duration once.
