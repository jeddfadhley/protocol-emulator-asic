# T55xx downlink receiver

**Claimed grade — pass.** `rx.pasm` assembles to 31 instructions on engine 0.
The firmware identifies the gaps, counts carrier cycles, decides each bit,
packs the bits MSB first and counts the bits in each frame. The host waits
for playback to finish, reads the captured words from packet RAM and joins
them into the requested strings. No signal pins are driven.

## Timing and framing

I used the whole cycles promised by TASK.md. In particular, each field-on
interval starts with a rising edge. I count that first high as cycle one.
This avoids accumulating timing error or needing to estimate the carrier
frequency. I don't try to distinguish a start gap from a write gap by width
because their ranges overlap.

- With 398–402 clocks per cycle, 45–55% duty and up to 8 clocks of
  relative edge jitter, either half-cycle lasts about 171–230 clocks
  including rounding. The two-clock input synchronizer delays both edges.
  At one tick per clock the program is waiting for low within 8 ticks of
  recognizing high, even when it has to finish a frame. It starts the
  timed wait for high one tick after recognizing low.
- TIMEOUT = 799 means the 800th unsuccessful evaluation traps. A normal
  low ends well before then. Even the shortest write gap adds 8 × 398
  clocks to the trailing low part of a cycle. The handler is waiting for
  the next rise within 812 ticks of the falling edge. Only the wait after
  a falling edge has a timeout, so a long gap produces exactly one trap.
- The initial carrier and all carrier after the 65th rise of a burst use
  X = 0xffff. A gap in this state starts reception. Otherwise X starts at
  64 and decrements once per rise. At a data gap the remaining count is
  33–47 for zero or 1–15 for one. Subtracting 24 separates these by sign.
  I store −24 in the CRC register with automatic CRC updates disabled.
- A 65th rise makes `jmp x--` fall through and leaves X = 0xffff.
  No data burst reaches it. Even the shortest post-frame carrier lasts
  30,000 clocks, comfortably past the 65th rise at about 25,736 clocks
  at most from the first. The final field-off can arm the receiver for
  another frame but cannot produce another word.

## Transfer format and limits

Autopush sends each full group of 16 bits. All five allowed lengths
leave either 2 or 6 bits in the ISR. The firmware explicitly pushes
that right-aligned remainder, then the frame's total bit length from Y.
This choice relies on the specified lengths. A multiple of 16 would
need a different convention for the trailing word. The host walks
backwards from each length, preserves leading zeros, then restores
wire order. No opcode or other content checks are applied.

Wide RX DMA starts at word 0 with COUNT = 1024. It consumes a pending
word on the next clock with no host competition during reception. There
are at most six words per frame, so about ten frames easily fit. Even
the shortest two-bit frame needs over 50,000 clocks including post-frame
power, and longer frames take more time per stored word. Reading COUNT
once gives the used size as 1024 minus COUNT. The host writes RAM_ADDR
once and reads exactly the used words. This costs one write and
1 + sum(ceil(bits / 16) + 1) reads, well inside the host limits.

## Manual and decisions

- In ISA §2.2 the timeout counts stalled evaluations. I used repeated
  level waits as in §3, WAIT sources. Since the firmware always waits
  for the opposite level, it cannot double-count a pulse. The sticky
  TIMED_OUT status is expected and doesn't need to be cleared to rearm.
- The tricky detail was combining ISA §2.4 with §3, MOV destinations
  and PUSH / PULL. A MOV into ISR resets its count to zero. I used an
  unconditional PUSH for the length and relied on PUSH clearing ISR,
  which also keeps leading zeros correct on the next partial word.
- Programming Chronium, “Host side” and “Tips”, explains the register
  writes and DMA but doesn't show how to collect a variable-length
  capture through the async bench. I checked `sw/pemu/hostapi.py` for
  `dma_wide` and `ram_read`, and used the wide COUNT register from ISA
  §3a to avoid the short channel's 128-word wrap.
- I took the runner's `info["clocks"]` to include the lead-in, as supplied
  by `stranger/kit/rxcommon.py`. The final frame is safely stored even
  before the last 2,000 clocks. I treated the final low as idle.

## Checks

`sender.py` generates the runner inputs locally. I used the default seed
5577. All three traces contain ten frames covering all five lengths,
including reset, an all-zero password, an all-one write, alternating
bits, and random payloads. I checked the generated run lengths as well
as the returned strings. The mixed trace has every count from 17 to 31
and 49 to 63.

- Fast uses 398 clocks, 45% duty, rise jitter +4, fall jitter −4,
  17/49 cycles per bit, and gaps one clock above the lower limits.
- Slow uses 402 clocks, 55% duty, rise jitter −4, fall jitter +4,
  31/63 cycles per bit, and gaps one clock below the upper limits.
- Mixed uses a period of 400.25 clocks rounded at the edges, varying
  duty (45–55%), independent jitter (−4 to +4), and varying bit,
  gap and power durations. The corner traces use the shortest and
  longest whole-cycle power intervals respectively.

To repeat from the repository root, run the following commands.

```sh
d=stranger/t55xx
for mode in fast slow mixed; do
    python3 -B "$d/sender.py" "$mode"
done
python3 -B stranger/kit/run_receive.py t55xx "$d/fast.txt" "$d/fast.json" --slow 220
python3 -B stranger/kit/run_receive.py t55xx "$d/slow.txt" "$d/slow.json" --slow 220
python3 -B stranger/kit/run_receive.py t55xx "$d/mixed.txt" "$d/mixed.json"
```

| Signal | Signal clocks | Extra clocks per host access | Exact match | Host rules |
| --- | ---: | ---: | --- | --- |
| Fast | 7,735,912 | 220 | 10/10 | OK |
| Slow | 13,746,800 | 220 | 10/10 | OK |
| Mixed | 10,652,722 | 0 | 10/10 | OK |

All three runs used 41 of 424 reads and 1 of 106 writes. These were
reference-model tests. The 220-clock delay approximates SPI latency.
I did not run RTL or the hidden signals.
