# NEC IR transmitter on Chronium — notes

## Claimed grade

**pass.** The host writes three FIFO words per message, the fields as given
(address, command, repeats; limit 7), nothing in finish(). The firmware does
all the protocol work: inverting address and command, LSB-first bit order,
pulse-distance timing, the 38 kHz carrier, the repeat codes and the 108 ms
frame cycle.

## Programs

| File | Engine | Instructions |
|---|---|---|
| `nec_tx.pasm` | 0 | 64 (exactly one page) |

Configuration (handin.py): CLKDIV 187, so one tick = 188 clocks = 3.76 µs;
SET_BASE 8, SET_COUNT 1 (pin 8 = uo_out[0]); OUT_RIGHT; PULL_THRESH 16.

Timing on the wire (measured from the trace by my checker):

| Item | Nominal | Sent |
|---|---|---|
| carrier period | 26.3 µs | 1316 clocks = 26.32 µs (37.994 kHz), high 376 clocks (duty 2/7) |
| leader mark | 9 ms | 342 periods = 9001.4 µs |
| header space | 4.5 ms | 4500.7 µs |
| bit mark / stop mark / repeat mark | 562.5 µs | 21 periods = 552.7 µs |
| space for 0 | 562.5 µs | 571.5 µs (bit time 1.124 ms) |
| space for 1 | 1687.5 µs | 1695.8 µs (bit time 2.248 ms) |
| repeat space | 2.25 ms | 2248.5 µs |
| frame start → first repeat start | 108 ms | 107.935 ms |
| repeat start → next repeat start | 108 ms | 108.03 ms |
| last start → next message's frame | ≥ 102.6 ms | ≈ 108 ms + a few ticks (more if the host is late) |

The frame's length doesn't depend on the data (16 ones and 16 zeros
always), so the padding to 108 ms is a fixed delay loop. The padding loops share one
loop, and only the outer count changes with context, so the two cycles are
off by 17 and 9 ticks (64 µs and 34 µs out of a ±5.4 ms tolerance).

Firmware structure: three `pull`s (a, c, r). It builds `~a<<8|a` in ISR
and moves it to OSR, then builds `~c<<8|c` in ISR. r goes in the CRC
register (CRC_IN/OUT off, so it is plain storage). The bit loop sends OSR, reloads it from ISR
once (event flag 0 marks the second half), and every path out of the bit
tail takes 7 ticks, so all bits are equal. The 9 ms mark and the final
562.5 µs mark are shared by the frame and the repeat code (flag 1 = repeat).
After each final mark the firmware pushes the number of repeats left. The
host counts zeros so finish() returns as soon as the last mark is out, not
after the trailing 108 ms padding.

## How I checked the waveform

`stranger/ir_nec/check_nec.py`, a decoder I wrote from TASK.md, reads
`run_handin.py --trace` output and checks:
- every carrier period within a mark (1250-1382 clocks)
- every high pulse ≤ one period
- marks split on low gaps > 80 µs
- mark length = first rise → last rise + one period
- every mark and space ±(5 % + 26.3 µs)
- 0/1 classification, LSB first, address/command inverse bytes
- repeat count, repeat cycle 108 ms ± 5 %, frame-to-frame ≥ 102.6 ms
- the LED is low at the end
- decoded messages equal the sent list

Runs on the model, using the judge's runner (`run_handin.py`):
- {4, 8, r=1}: OK. 36 marks; host rule OK (3 writes).
- {0x00, 0xFF, 0}, {0xFF, 0x00, 2}, {0x5A, 0xA5, 0}, back-to-back: OK.
  106 marks, all decoded correctly. Every carrier period is 1316 clocks.
  Frame-to-next-frame cycles 107.97 and 108.07 ms; repeat cycles 107.94
  and 108.03 ms. LED low before the first mark and after the last;
  finish() returns about 2,000 clocks after the last mark.

A longer 6-message random run did not finish within my session's
time limit (the model runs at about 16 µs per clock), so r = 3 was not run
end to end. Its path is the same repeat loop as r = 2, with a counter in
CRC. I did not run the RTL; the manual says the model matches it on every clock.

## Manual: hard, missing or unclear

- programming.md, "Instructions": `set` has only a 5-bit immediate. The manual
  never shows how to load larger loop counts. I used nested loops and a
  bigger CLKDIV (tick = 188 clocks) instead.
- isa.md 3, "JMP conditions": no flag condition for `jmp`. I used `skip
  !flag n` + `jmp`, as 2.5 suggests.
- isa.md 2.4 / 3 "MOV destinations": it is clear that `mov osr, isr` sets the OSR count to 0 (full) and
  `jmp !osre` tests the count. It took some reading to confirm that `in osr, 8` (OSR as an IN
  source) exists. The sources table under "Sources (IN [7:5] and MOV [2:0])" lists it.
- The manual mentions `python3 -m pemu.asm --timing`, but `pemu/timing.py` is
  not in sw/pemu here. I counted ticks by hand and measured them on the trace.
- The host-side `send(bench, msg)` budget counts writes only. I poll STATUS and
  pop the RX FIFO (reads), assuming reads are free as TASK.md says.

## Decisions I was unsure about

- Mark lengths are whole carrier periods: 21 periods (552.7 µs, -1.7 %)
  for 562.5 µs, 342 periods for 9 ms. Spaces are set so that bit times are
  nominal (1.124 / 2.248 ms).
- Duty 2/7 (28.6 %), between the recommended 1/4 and 1/3. TASK.md says duty
  isn't judged.
- After a message with no repeats, the next frame waits out the full 108 ms
  cycle from the last start ("each new frame starts at least 108 ms -5 %
  after the previous start").
- finish() relies on the RX words the firmware pushes (`push noblock`). The
  host drains the RX FIFO every time it polls, so it holds at most a few
  words and cannot overflow.
