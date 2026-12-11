# tdm_audio on Chronium: notes

## Claimed grade: **pass**

The firmware makes all of the signalling: bit clock, frame sync and data, plus every
timing decision. The host only stores each message's samples, as 16-bit
two's complement words in slot and frame order (`s & 0xFFFF`), in the packet RAM
and starts DMA channel 0. Per message it writes 1 (RAM_ADDR) + 16 × frames
(samples) + 1 (DMA0) = 16F + 2 words. The limit is 32F + 4. finish() makes only reads.

## Programs

| file | instructions | engine |
|---|---|---|
| `tdm_tx.pasm` | 20 (one page, origin 0) | engine 0, CLKDIV 0 |

Configuration: side-set 2 bits at pin 8 (bit 0 = BCLK pin 8, bit 1 = FS pin 9),
OUT_BASE = SET_BASE = 10 (data, 1 pin), MSB-first, autopull at 16, Y = 252.

How it works:
- One bit clock is 4 ticks = 80 ns (12.5 MHz, +1.7 %). The clock is low for 2 ticks, then high for 2 ticks.
  Data and FS change only at the falling edge, 40 ns (0.5 T) after the rising edge.
- At the start of each message: `pull block` waits for the first word. A lead-in bit
  with FS high gives the rising edge before slot 1's MSB. Then 256 bits per frame:
  bit 0 is unrolled (it reloads X from Y), bits 1..253 use a 2-instruction loop, and bits 254–255 are unrolled.
- In bit 254, `skip !txdata` + `jmp more` decides in one instruction whether
  another frame is queued in the TX FIFO. If one is, bit 255 (slot 16 LSB) is sent with FS high
  and the next frame follows with no gap. This also runs one message straight into the next when
  its DMA has already started. If no frame is queued, FS stays low, the
  clock stops low after slot 16's LSB rising edge, data goes low, and a pause of at least
  128 clocks follows before the next message's lead-in. The pause keeps a restart from looking like a
  short, out-of-range clock period.
- During a message the TX FIFO never runs dry: DMA moves 1 word per clock, and the engine needs 1 word per 64 clocks.
- send() first polls (reads only) until DMA channel 0's COUNT is 0. That means the previous
  message's words have all reached the FIFO, so RAM words 0..95 can be reused.
  finish() polls until DMA is done, the TX FIFO is empty and the PC is in the idle code.

## How I checked the waveform

- `check.py` is my own decoder and limit checker, written from TASK.md. It
  works on the `run_handin.py --trace` file. It checks that:
  - the lines are low before the first message;
  - no other pin changes;
  - FS and data never change on a rising-edge clock, and always change ≤ 0.8 T after the previous rise;
  - every period inside a burst is 73.2–89.5 ns;
  - high and low times are ≥ 0.35 T;
  - FS is low in pauses and its pulses are exactly 256 edges apart;
  - no edges fall outside frames, apart from the lead-in;
  - the decoded frames (MSB-first, signed) equal the messages;
  - pauses happen only at message boundaries.
- `run_handin.py` with 12 messages (1 to 6 frames, including the TASK.md example and the extreme values):
  host rule OK, 45 frames, one continuous stream, decode OK.
- `slowrun.py` makes host writes and reads cost 0, 3, 40 or 140 extra clocks (≈ SPI on the RTL) and adds
  random gaps before send(). 4 seeds × 4 costs all pass. They cover both the paused case and the
  continuous case at message boundaries.
- Mutation check: flipping one data level, or moving one edge by one clock, is reported by check.py.
- I could not run the RTL here. The design relies only on documented
  cycle behaviour (CLKDIV 0, side-set, autopull, skip, DMA).

## Manual: hard, missing or unclear

- programming.md, "Assembler": `python3 -m pemu.asm --timing` is documented, but it fails with
  `ModuleNotFoundError: pemu.timing`. timing-table.md and the example programs are not present.
- isa.md section 1 / section 4: the manual does not say directly whether an engine can read back its own output pins 8–14
  without loopback. Inputs 8–14 are `ui_in`, so I assumed it cannot, and recorded the
  frame decision in the program path instead.
- TASK.md, "Host": the manual does not say how fast the host is. The model bench writes one word per clock, and the RTL uses
  SPI. My send() therefore never assumes a speed. It waits for DMA by reading.
- Decided, unsure: what counts as a "pause" between messages. Any restart waits ≥ 128
  clocks (≥ 1.6 µs) with the clock low and FS low, so a judge cannot read it as a slow
  period. When the next message's data is already queued, the stream continues without a gap
  instead, which TASK.md allows.
- Decided: each message after a pause begins with one lead-in bit clock (FS high, data low).
  This is the rising edge "just before the one that samples slot 1's MSB". It carries no payload.
