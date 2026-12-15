# f16a: TESSERA-1 sender: notes

## Claimed grade: **pass**

The firmware produces all of the protocol: the prefix-code segmentation of
the bits, every run's (H, G) width, SYNC, END, the padding bit, the CRC-12
(computed on chip by the engine's CRC unit as the bits go out), and the
inter-frame gap. The host only moves the message's values. For each message
it writes the bytes `C<<4|L, D0, D1, ...` (L = len(data)), packed MSB first
two to a 16-bit word, into the packet RAM, and starts DMA channel 0. The DMA
feeds the words to engine 0's TX FIFO.
Host writes per message: RAM_ADDR + ceil((L+1)/2) RAM_DATA + DMA0, which is
at most L + 5, the allowed ceil((4+8L)/8)+4. That is 3 writes for L = 0 and
10 for L = 14. `finish()` makes 0 writes and only polls.

## Programs

- `tessera_tx.pasm`, engine 0: **100 instructions**. That is 39 words in
  page 0 (idle/setup, SYNC, END, gap) and 61 words in page 1 (the codeword
  decoder and the run timing), with 25 `nop` words that pad page 0 so the
  decoder starts on page 1. Each `ljmp` counts as 2 words; the program is
  125 words in all. It runs at CLKDIV 1, so 1 T = 25 ticks.

How it works:
- Y holds (bits of R still to send) - 1. The firmware works it out from the
  L field of the first word (`out y,4` on a copy of the word), as
  8(L+1)+11.
- Every bit fetch takes the same 5 instructions:
  `set x,11 / skip x!=y / mov osr,crc / out x,1 / jmp y--`. When 12 bits
  remain, the `mov osr, crc` is not skipped. It replaces the data with the
  CRC, which is left-justified with its low 4 bits 0, so a pad bit comes out
  as 0. CRC_OUT feeds every data bit to the CRC unit, and the unit is
  preloaded with 0x5A50 by the firmware before each frame.
- Each prefix-tree leaf waits to 50·H clocks, then drops the line. The low
  tail checks Y < 0 (all R bits sent) and then goes either back to the next
  rise at 50·G or into END. Every path is padded so that every run is exactly
  nominal.
- After END: 2048 clocks of loop, then about 50 clocks of setup, which gives
  a 2100-clock gap when the next data is waiting. Flag 0 is raised while the
  firmware is idle. The host uses it only to know when setup is done and when
  the last frame is out.

## How I checked the waveform

`check.py` (in this folder) is my own strict receiver, written from TASK.md
alone. It follows the receiver rules 1–7: class windows, SYNC/END, the gap
of at least 1000, the frame-duration rule, the exact sender symbols with the
padding rule, and the CRC. It also has an encoder that checks every run
against its nominal length.
- The encoder/CRC agree with the spec's examples: 0x5A5, 0x656, 0xA34, and
  the 13 symbols of the `{"chan":3,"data":[165]}` example.
- Through `stranger/kit/run_tx.py --trace`, the first frame's edges in µs
  after the SYNC rise are ^0 v5 ^6 v7 ^8 v10 ^12 v13 ... ^39 v41. That is the
  example's list exactly.
- `check.py` runs the hand-in the way the runner does (same `txcommon.run`,
  same host-word rule). It decoded every message correctly, with every run at
  its exact nominal length (D − N = 0), gaps of 2100, and no host-rule
  problems, on:
  - all L = 0..14,
  - all-zero and all-0xFF payloads,
  - L = 0 with C = 15,
  - 40 random tests of 8–16 messages each.
  The sample covers frames that end with and without the pad bit, and the
  data→CRC switch at every position inside a codeword.
- Negative controls: my receiver rejects a changed symbol (CRC), an extra
  pad symbol, a short END and a short gap.

I have not run anything on the RTL. The firmware's edges depend only on its
own ticks, not on host timing. The data is all in RAM before the DMA starts,
and the frame waits on `pull`, so a slower SPI host can only lengthen the
gap, never a run inside a frame. Host traffic during a frame is reads, plus
RAM writes for the next message once DMA count = 0. Per isa.md §2.1's table,
neither of these moves an engine's edges.

## Hard, missing or unclear in the manual

- programming.md "Syntax": it does not say that the assembler refuses a
  `jmp` to a label in another page. I found that out from the error
  message, and padded page 0 by hand. A `.org`/`.align` directive would
  help.
- isa.md §2.4/§2.3: it is not said outright whether `out x, n` with n > 1
  feeds the CRC. "every completed `OUT dst, 1` feeds its bit" reads as
  n = 1 only. I relied on that (`out null,4 / out y,4` to read L without
  feeding the CRC), and the correct CRCs confirm it.
- isa.md §1 / bench: before PIN_OE is set, pin 0 reads high (pulled up), so
  the setup sets PIN_OUT = 0 before PIN_OE = 1. The capture starts after
  that.
- Decision: TASK.md says the sender's gap should be nominally 1500–3000. The
  firmware gives 2100 whenever the host's next data is already in the FIFO.
  With the pipelined host here (the next message is queued while the current
  one is still going out) that happens every time on the model. A host that
  is late could only make the gap longer, and receivers check only ≥ 1000.
- Decision: packing the message bytes two to a word (with L = len(data) in
  the first byte) is treated as moving values, not as host help. No coding,
  timing, padding or CRC is computed on the host.
