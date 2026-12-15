# parallel (IEEE 1284 compatibility mode, host side) on Chronium

## Claimed grade: **pass**

The firmware does the whole data transfer cycle: it waits for Busy low, drives D0-D7, waits the setup time,
pulses nStrobe and holds the data. The host only pushes the message bytes, one byte per TX FIFO word.
That is n words for an n-byte message, within the limit of n + 4. It also polls STATUS (reads are free)
so that no push is dropped. finish() writes nothing. It only reads STATUS and PC0 until the FIFO is empty
and the engine is stalled on `pull`.

## Programs

- `parallel_tx.pasm`: **8 instructions**, engine 0, CLKDIV 0, OUT_BASE 0 / OUT_COUNT 8 (data),
  SET_BASE 8 / SET_COUNT 1 (nStrobe), IN_BASE 8 (Busy = ui_in[0]), OUT_RIGHT (low byte of the word).
- Cycle: `pull` → `wait 0 pin 0` (Busy low) → data out, 50 clocks → nStrobe low, 50 clocks → nStrobe high,
  then at least 50 clocks of hold, plus the pull and Busy wait before D changes again.
  Each of the three times is 1.0 µs, against the 750 ns (37.5 clock) minimum. The strobe pulse is far
  below the 500 µs maximum.

## How I checked the waveform

- `stranger/kit/run_handin.py` with `--trace`, with the TASK example `[1B 40 48 69 0D 0A]` and then
  `[00 00 FF]`. In the trace the data changes at clock 30, nStrobe falls at 80 and rises at 130, and the
  next data comes at 182. That gives setup 50, width 50 and hold 52 clocks, and the host rule is OK.
  The kit runner has no printer attached, so Busy stays low there.
- `check.py` (in this folder) is my own decoder and limit checker, written from TASK.md. It also has a
  printer model built from the TASK.md description: Busy rises 5 clocks after nStrobe falls, then a random
  0.5-20 µs of processing, then nAck low for 5 µs, then Busy falls 0.5 µs later. It runs the hand-in through
  `r5common.run`, which is the judge's host-word rule, with a 10,000-clock tail. It then checks:
  - the bytes decoded on the nStrobe falling edges against the messages
  - setup, width and hold of at least 38 clocks
  - no data change while nStrobe is low
  - no strobe with Busy high on the clock before or the clock of the fall
  - the last hold is complete, and nStrobe is high at the end

  Seeds 1-5 passed, 6-8 messages each, 1-40 bytes, including runs of repeated bytes.
- Mutation check of the checker: with the Busy wait removed and the delays cut to 36 clocks, it reports the
  setup, width and Busy violations. So the checker does catch bad timing and bad handshakes.

## Hard, missing, unclear, and decisions made

- **nStrobe at power-up.** isa.md §1 (reset strap) says pins 8-14 come out of reset at the level of
  ui_in[7]. On the bench that is 0, so nStrobe is low on clock 0. The first write in setup() (`PIN_SET`
  bit 8) raises it on clock 1. That is a rising edge, not a falling one, so I take it to be no strobe. The
  hand-in cannot control the strap. If the judge's printer counted this initial low as a strobe, Busy
  would come up at the start, but the firmware still waits for Busy low, so there would be no violation.
- **Data pins.** The value 0 is written before the drivers are enabled (isa.md §1's glitch-free
  enable). The data lines go from pulled-up 0xFF to 0x00 in setup(). That is not a strobe.
- **Busy timing.** Busy is read through the 2-flop synchronizer (§1 "Input synchronizer"), so the firmware
  sees it 2 clocks late. That is harmless here. The printer raises Busy about 5 clocks after the fall, and
  the firmware checks again only after a 50-clock pulse and a 50-clock hold. By then Busy is high, so the
  wait cannot pass on a stale low. I do not check Busy again just before the fall: in Compatibility mode
  Busy only rises in answer to a strobe.
- **nAck** is ignored. TASK.md allows the next byte as soon as Busy is low.
- **Manual.** It was clear enough for this task. One small gap: programming.md's syntax table does not say
  whether `pull` without `block` blocks (as on PIO). I wrote `pull block` explicitly. isa.md says OUT with
  OUT_RIGHT takes bits from bit 0, which I used for LSB = D0.
