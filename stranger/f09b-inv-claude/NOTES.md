# f09b — TRIWALK sender

## Claimed grade: **pass**

The firmware makes every part of the protocol: the START run, the run
lengths (40/60/80 samples), the cyclic class walk (+1 for a 0 bit, +2 for
a 1 bit), the alternating levels, the framing (node 7 bits, count 4 bits,
data bytes, CRC 8 bits, MSB first), the CRC (computed on chip by the CRC
unit), the END MARK and the gap of 1,041 samples or more.

The host passes only the message's values, one word each: node, len(data),
then each data byte. It writes them into the packet RAM and starts DMA
channel 0, which feeds engine 0's TX FIFO. That costs RAM_ADDR + (2 + k)
RAM_DATA + DMA0 = **k + 4 writes** (the limit is k + 5). It waits for the
previous message's DMA with reads only. `finish()` is not defined.

## Programs

| file | words | notes |
|---|---|---|
| `triwalk.pasm` | 127 words loaded (99 instructions + 28 `nop` padding words that fill page 0, so the slot code starts at page 1) | engine 0, CLKDIV 0 |

`gen.py` generates `triwalk.pasm` and documents how the delays were
computed. The judged file is the `.pasm`.

Design (CLKDIV 0, so 1 tick = 1 clock = 1 sample):

- The only pin write is `mov pins, ~pins` (OUT_BASE 0, OUT_COUNT 1),
  with `CTRL.LOOPBACK` on so that `pins` reads back the driven level. Each
  run is the tick distance between two of these writes.
- Page 1 has three "slot" blocks, M_c, one per class c of the run being
  sent. Every path through M_c, from its edge to the next edge, takes
  exactly 40 + 20c ticks (delays computed in gen.py). On the way, it fetches
  the next bit (`out x, 1`, which with SHIFT.CRC_OUT also feeds the CRC) and
  jumps to M_(c+1) for a 0 bit or M_(c+2) for a 1 bit. A 0 bit enters
  through a one-tick `nop`, which balances the not-taken `jmp !x`.
- Fields: OSR is preloaded with node<<4|count (11 bits) and drained bit by
  bit. When the OSR is empty (`jmp !osre`), Y (bytes left) selects the next
  field:
  - Y > 0: pull the next data byte.
  - Y = 0: load the CRC (CRC register >> 8 through the ISR with IN_RIGHT)
    and set Y = 0xFFFF.
  - Y = 0xFFFF (`skip !xneg`): send the END MARK, which repeats the class.
  - Then the line returns to 1, followed by a 1,024-tick gap loop and the
    next frame's setup.
- At the start of each frame the CRC is preset to 0x5A00 (built in the
  ISR). The polynomial is 0x3100, left-justified, and matches the spec's
  bit rule.

## How I checked the waveform

- `check.py` runs `stranger/kit/run_tx.py f09b MSGS.json --trace` (the
  judge's runner) and splits bit 0 of the trace into runs from the clock
  `setup()` returned. It then applies my own implementation of TASK.md's
  "Receiver, exactly", steps 1–6: segmenting at ≥ 500-sample 1-runs, the
  START window, class windows, steps, END MARK position, n = 19 + 8k, the
  count field and the CRC. Separately, it checks that every frame run is
  **exactly** nominal (200/40/60/80) and every gap between frames is ≥ 1000.
- The decoder's CRC reproduces both spec examples (0x30 and 0xDD). Its
  negative controls flag a changed class (CHECK), a 95-sample run (TIMING)
  and a cut-off capture (CUT OFF).
- The spec example `{"node":5,"data":[167]}` gives exactly the edge times
  in TASK.md (0, 4.0, 5.2, … 36.4, 37.6 µs).
- Results:
  - 80 runs with the final hand-in (the example; edge cases: node 0/127, 0 and 14 bytes, all
    0x00 or all 0xFF; an empty run; 71 random runs over 3 seeds of 8–16 messages) all
    decode exactly, with no problems and nominal timing.
  - Host rule OK in every run.
- `slowhost.py` slows every host access to 220, 400 or 1000 clocks, as an
  SPI host would be on the RTL: 42 runs, all pass. An earlier version that
  pushed straight into the FIFO starved mid-frame at 400 clocks per access.
  That is why the hand-in uses DMA.

## Manual: what was hard, missing or unclear

- **isa.md §1 / §2 "Sources"**: the manual does not say outright whether
  `mov pins, ~pins` on a pin the chip drives reads back the driven level
  outside loopback. That depends on the board (uio_in) and goes through
  the 2-clock synchronizer. I chose `CTRL.LOOPBACK`, whose read-back is
  documented exactly ("pins 0-7 read PIN_OE ? PIN_OUT : 1", no
  synchronizer delay). I assume that loopback changes only the inputs and
  not the judged outputs, which is how I read §1.
- **programming.md "Syntax"**: there is no `.org` directive, so starting
  code on page 1 needs padding (I used `nop`). The manual does not say how
  `ljmp ... [d]` splits the delay. From asm.py, the `page` word gets no
  delay and the `jmp` gets all of it. Either way the total is 2 + d.
- **isa.md §2.4 / SHIFT**: IN_RIGHT is described only as "new bits enter
  at bit 15". The behaviour I relied on (ISR = ISR>>n | src<<(16-n)) is
  confirmed by the waveform (correct node/count/CRC fields).
- **TASK.md "Host"**: I decided that sending len(data) as its own word is
  giving a message value (the length of `data`), not framing. The firmware
  still places the count field in the bit stream itself. Node and count
  are separate words, and the firmware packs them.
- Unsure: TASK.md says the RTL rerun does host accesses over SPI. I made
  the timing independent of host speed (DMA, with waiting by reads only)
  rather than rely on ~220 clocks per access. The only stall left is the
  `pull` at frame start, which falls in the idle gap.
