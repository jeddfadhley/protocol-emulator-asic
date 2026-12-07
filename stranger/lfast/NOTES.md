# LFAST transmitter on PEMU

**Claimed grade: pass** (see "Residual risk" below; the risk comes from the
decoder, not the firmware).

Judge's last output line:

    lfast: PASS  (27725 clocks, decoder lfast)

The second judge (real sigrok-cli) could not be run: `sigrok-cli` is not
installed on this machine. `judge.py --export` works and writes the session.

## What is sent

- `lfast_tx.pasm`, engine 0: **47 instructions** (one 64-word page).
- Data line on pin 8 (`uo_out[0]`), NRZ, MSB first. The line idles low.
  One bit is 10 clocks (CLKDIV 0, 10 ticks), so 5 Mbit/s at 50 MHz,
  LFAST's slow speed.
- A frame is sync `0xA84B`, then the header byte (size[3], channel type[4],
  CTS[1]), then the payload (1/4/8/12/16/32/64/36 bytes, given by the
  header size), then the sleep bit (0) and an idle gap of about 32 bits.
- The scenario sends 16 frames in random order: one of each of the 8 sizes,
  plus 8 more one-byte frames. Each uses a random data channel A-H (types
  4-11) and random payload bytes from rng. The expected texts are the
  decoder's `payload` annotations, one `"%02X"` per payload byte.

## Who does what

- Firmware: the whole signal. It generates the sync pattern itself with
  `set pins` sequences, reads the header's size field (`mov x, ::osr`, then a
  jump table entered with `mov pc, isr`), works out the bit count
  (header + payload) itself, shifts the bits out, and adds the sleep bit and
  the gap. It drops the padding byte at the end of a frame (the next frame
  starts with an explicit `pull`).
- Host: only feeds data. It packs each frame's bytes (header, payload) two
  to a 16-bit word, pads odd frames with a zero byte, writes them to the
  packet RAM and starts DMA channel 0 (`DMA0_ADDR`/`DMA0_COUNT`), so the TX
  FIFO never runs dry at wire speed. The host computes no checksum or length
  (LFAST has no CRC).

## Residual risk: a decoder limit, not a firmware one

The decoder gives up on an edge after `9.4 * bit_len` from the end of the
sync until the first edge it sees in the payload (`handle_sync` and
`handle_header` set `timeout = 9.4 * bit_len`; `handle_payload` changes it
only once a payload bit has been processed). If the run of equal bits that
starts at or before payload bit 0 lasts 10 bits or more (and is not the
frame's final run into the sleep bit and idle), the timeout fires mid-frame.
The decoder then counts 9 bits of the wrong value, resets, and later reports
wrong-sync warnings. No transmitter can avoid this: such a frame is valid
LFAST that this decoder cannot read.

- 1-byte frames are always safe: their final run ends in the sleep bit or
  idle, which the decoder treats correctly.
- Multi-byte frames: I chose CTS = NOT(last bit of the channel type), so the
  header ends with a 1-bit run. A frame then fails only if CTS plus payload
  bits 0-8 are all equal, or payload bits 0-9 are all equal: 3/1024, about
  0.3% per multi-byte frame. With 7 such frames that is about 2% per seed.
  I measured 1 failure in 200 seeds (seed `lfast:s132`:
  CTS = 1 and the 64-byte payload starts `FF 8x`). Every other seed passed.
- I kept all 8 sizes in the test, rather than sending only 1-byte frames
  (which would always pass), so that the firmware's size table is exercised.
  If the final seed draws such a payload, the verdict will be FAIL for this
  reason only.

## Manual notes (unclear or hard parts)

- docs/isa.md section 3, "MOV destinations": `mov pc, isr` takes the low 6
  bits (stated for `OUT PC`/`MOV PC` under the encoding table). I relied on
  this for the jump table, and on `in` shifting left with the new bits at
  bit 0 (2.4), to make the index `2 * bitrev3(size) + 1`. Both worked as I
  read them.
- The manual has no "shift X" instruction. I first planned `mov x, x + x`
  (2.5 add) and in the end used `mov x, ::osr` plus `in` into ISR. Saying
  in programming.md that ISR can serve as a scratch "shift/assemble"
  register would help.
- docs/programming.md says programs may be up to 512 words, but isa.md
  section 2 still says "64-word instruction memory" in the body text. Not
  a problem here (47 words).
- `pull_thresh = 16`: the register field is 4 bits, so 16 is stored as 0,
  which "means 16" (2.4). This worked through `EngineConfig`.
- The decoder ignores the sleep bit unless it differs from the last payload
  bit. I chose sleep = 0 = idle level, which decodes as "No sleep" through
  the decoder's timeout path. I made the idle gap long (about 32 bits) because
  the decoder's end-of-frame timeout can fire up to about 8 bits after the
  sleep bit, and a new sync before it fires would merge into the old frame.
