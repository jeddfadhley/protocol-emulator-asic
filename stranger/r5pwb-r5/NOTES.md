# r5pwb: PWB transmitter on Chronium

## Claimed grade: pass

The firmware makes every edge. The host only pushes the message: one word
with the byte count n, then one word per data byte (n + 1 host words per
message; the limit is n + 4). finish() uses no writes; it only reads.

## Programs

| File | Instructions | Engine |
|---|---|---|
| `pwb_tx.pasm` | 21 words (wrap 0..20, no side-set, no trap) | engine 0, CLKDIV 49 |

## Design

- CLKDIV 49, so one tick is 50 clocks, or exactly 1 µs at 50 MHz. Every width
  is a whole number of ticks: start 40, bit 0 = 10, bit 1 = 20, low 10, and
  170 µs low between frames. There are no rounding errors.
- DATA = pin 8 (uo_out[0]), driven by `set pins` (SET_BASE 8, SET_COUNT 1).
  The pin is always driven and resets low (reset strap `ui_in[7]` low), so
  the host never writes a pin register.
- The X register counts the bytes left in the frame. Bits are counted with the
  OSR count (`jmp !osre`, PULL_THRESH 16) after `out null, 8` drops the top
  byte of each 16-bit word. Y holds the current bit (`out y, 1`, `jmp !y`).
- The low phase between pulses has two paths: the next bit (through `pad`)
  and the next byte (`pull`, `out null, 8`). Both paths take exactly 10 ticks.
- After the last falling edge, the firmware stays low for 8 + 160 ticks and
  then runs `pull` + `out`. The next start rises at least 170 µs later, or
  later still if the host is slow.
- Mid-frame, `pull block` waits on the host. The host fills the 4-deep FIFO
  with `bench.send`, which polls STATUS (reads are free). Each byte takes at
  least 160 µs on the wire, so the host keeps far ahead.
- finish() polls PC0 and STATUS. It returns once the engine is at PC 0,
  stalled on the next count, with an empty TX FIFO. At that point the last
  falling edge is already out and has been followed by 170 µs of low.

## How I checked the waveform

`check.py` (in this folder) is a decoder I wrote from TASK.md. It reads the
`run_handin.py --trace` output and takes DATA from bit 8. It splits frames
at lows of 150 µs or more and checks these limits: start 35..45 µs, bit
0/1 widths, in-frame lows 8..12 µs, and DATA low at the start and end. It
then decodes the bytes MSB first and compares them with the messages sent.

I ran it with `msgs.json` (12 messages): `[0x80,0x01,0xFF]`, `[0]`, 16×0xFF,
16×0x00, `[0xA5]`, a random 16-byte message and 6 random messages of
random length. Results:

- Host rule OK.
- All 12 frames decode correctly.
- The only pulse widths are 500, 1000 and 2000 clocks.
- The only low gaps are 500 and 8500 clocks.
- 1785 pin changes = 2 × 892 pulses + 1. Nothing but pin 8 moves.
- The run is 1.22 M clocks, well under 10 M.

Reproduce from the repository root:

    python3 stranger/kit/run_handin.py r5pwb stranger/r5pwb/msgs.json --trace .tmp/t.txt
    python3 stranger/r5pwb/check.py stranger/r5pwb/msgs.json .tmp/t.txt

## Manual: hard, missing or unclear

- **TASK.md cites spec/SPEC.md, which is not in the repository.** I relied
  only on the facts in TASK.md.
- **isa.md §2.4 / §3 (OSR count and `jmp !osre`).** I had to work out that
  `out x, 16` right after `pull` leaves the OSR "empty" (count 16), so the
  first pass through the low phase takes the next-byte path. The manual
  implies this but does not say it outright.
- **isa.md register map (PC0, STATUS.STALLED).** It is not stated whether
  PC0 reads a PC relative to ORIGIN. I used ORIGIN 0, so the question does
  not matter here.
- **programming.md (`pull` syntax).** The table says `pull [ifempty]
  [block|noblock]` but not which is the default. I wrote `block` explicitly.

## Decisions I was unsure about

- **The count word.** I decided that the byte count is one of the message's
  fields, not protocol work. The host computes only `len(msg)`, with no
  coding or timing.
- **The inter-frame gap.** I chose 170 µs to leave margin over the 150 µs
  minimum. TASK.md sets no upper limit.
- **The RTL run.** Over real SPI, host writes are slower, but the FIFO
  margin is about 160 µs per byte (8,000 clocks) against roughly 200 clocks
  per SPI word. I did not run the RTL here (it is not available), so this
  part is reasoned, not tested.
