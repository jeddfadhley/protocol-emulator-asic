# LFAST transmitter on Chronium: notes

## Claimed grade: pass

The firmware produces every protocol bit and its timing. That covers sync
0xA84B, the size code (Table 20-10 mapping), the channel type 4 + ch, the
CTS bit, the payload, the sleep bit 0 and the idle time of at least 100 clocks.

The host only packs the fields into words:
- the control word `len(data) << 8 | ch << 5 | cts << 4`
- the data bytes, two per word with the first byte high. An odd last byte
  goes in the high half and the low half is 0.

It writes them to the packet RAM and starts DMA channel 0, which feeds
engine 0's TX FIFO. The host never computes a size code, a channel type, a
sync or a bit count.

**Decision on `len`.** The host passes `len(data)`, the byte count, as a
raw number. I count it as one of the message's fields, since the message
carries it implicitly. The firmware converts it to the size code itself.

**Host writes.** Each message takes RAM_ADDR + (1 + ceil(len/2)) RAM_DATA
words + DMA0 = ceil(len/2) + 3 writes. The limit is len + 5. finish() uses
0 writes and only polls. Before rewriting the buffer, send() polls (reads
only) until DMA channel 0's COUNT is 0. At that point every word of the
previous frame has left the RAM, so the engine is never starved.

## Programs

- `lfast_tx.pasm`: **56 instructions** (one page, origin 0, CLKDIV 0, engine 0).
  - TXP is pin 8. OUT_BASE = SET_BASE = 8, SET_COUNT = 1.
  - Autopull is on with PULL_THRESH 16, shifting left (MSB first).
  - One bit = 10 ticks = 10 clocks = 200 ns.
  - 29 instructions parse the control word, before the sync. The size
    code comes from len>>2 with three `skip x!=y` / `set x` fix-ups
    (8→5, 9→7, 16→6). The bit count 8·len is kept in the CRC register,
    which never steps because CRC_IN/CRC_OUT are off.
  - 12 `set pins` give the sync (runs of equal bits merged).
  - 8 `out pins,1` give the header. The last one is followed by
    `out null,8`, so that the next `out` autopulls the payload.
  - A 2-instruction loop gives the payload (`out pins,1 [8]`, `jmp x--`).
  - `set pins,0 [31]` gives the sleep bit, then 3× `nop [31]` of idle.
  - Every path is fixed length, and no instruction can stall inside a frame.

## How I checked the waveform

1. I wrote `check.py`, an independent decoder written from TASK.md:
   - It finds each frame at its first rising edge and samples each bit
     mid-bit (t0 + 10k + 5).
   - It checks sync 0xA84B, the header fields against the message, the
     payload bytes and the sleep bit = 0.
   - It checks that every edge is within ±1 clock of t0 + 10k, that there
     are at least 100 idle clocks from the end of the sleep bit to the next
     frame, that TXP is 0 at the start of the trace, and that there are no
     extra edges.
2. I generated messages with `genmsgs.py`:
   - every length (1, 4, 8, 12, 16, 32, 36, 64) and every channel, both CTS values
   - all-0x00, all-0xFF and all-0x55 payloads, plus random data
   - the TASK.md example
3. I ran them with `stranger/kit/run_handin.py lfast … --trace`:
   - Seed 1: 41 messages, ALL OK.
   - Seed 7: 81 messages, ALL OK.
   - Host rule OK in both runs.
4. Measured results:
   - All edges land exactly on the 10-clock grid (0 clocks of error).
   - The shortest idle gap is 147 clocks.
   - The example `{"ch":5,"cts":1,"data":[0,255,18,52]}` gives header `00110011`.
5. I checked that the checker itself detects errors:
   - one edge moved by 2 clocks → reported
   - one pin change deleted → reported as wrong data
6. Not done: I did not run it on the RTL. I rely on the manual's statement
   that the model matches the RTL on every clock. Nothing in the frame
   depends on host timing: DMA fills the FIFO at one word per clock long
   before the engine needs it, and the host touches the RAM only after the
   DMA has finished.

## What was hard, missing or unclear in the manual

- **programming.md "Assembler"** documents `python3 -m pemu.asm --timing`,
  but `pemu.timing` is not in `sw/pemu/`, so the command fails. I counted
  ticks by hand and checked them on the trace instead.
- **isa.md 3a / programming.md "Tips"**: it is clear that a DMA COUNT of 0
  means idle. It is less clear exactly when a word reaches the FIFO
  relative to COUNT reaching 0 (it "lands at the end of the next" clock).
  finish() therefore also waits for TX level 0 and for the engine to stall
  at PC 0. Reads are free, so this costs nothing.
- **isa.md 2.4**: it is not stated outright that an explicit `pull block`
  refills the OSR whatever its count, when autopull is on and the OSR still
  holds 8 unused bits after a 1-byte frame. I assumed it does (the PIO
  rule). The 1-byte frames in the tests confirm it on the model.
- I used the CRC register as a third scratch register, assuming that
  `mov crc, isr` / `mov x, crc` with CRC_IN/CRC_OUT off is plain storage.
  isa.md 2.3 implies this, and the model agrees.
- I could not reach the protocol spec (no network). I used the field
  layout from TASK.md as given: sync, then header MSB first
  (size, type, CTS), then payload, then sleep.
