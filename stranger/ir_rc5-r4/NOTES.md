# ir_rc5 on PEMU: notes

**Claimed grade: pass**

Judge's last output line (dry-run seed):
`ir_rc5: PASS  (11535860 clocks, decoder ir_rc5)`

The same scenario with another seed (8 frames, `.tmp/dbg.py`, stand-in
decoder) also matched exactly. The real sigrok-cli (second judge) was not
run here (I have no sigrok-cli in this sandbox). The trace has only clean
edges at 1.0000x nominal timing, so I expect it to agree.

## What runs where

- `rc5_tx.pasm`: **10 instructions**, engine 0. It makes every edge of every
  frame: 4 half-bits of idle, then 14 Manchester bits (S1, S2, toggle,
  5 address bits, 6 command bits, MSB first), then back to idle.
  One tick = 1389 clocks (CLKDIV 1388) at 50 MHz; a half-bit is 32 ticks =
  888.96 us (RC-5: 64/36 kHz / 2 = 888.9 us). Every path through the bit
  loop is 64 ticks.
- The host does only setup and feeding: it sets the pin's idle level high
  (PIN_SET, as the example does), and packs each frame's 14 bits into one
  FIFO word (`frame_word`: S1 = 1, S2 = NOT command bit 6, toggle, address,
  command[5:0], shifted left by 2). Packing is not protocol computation;
  there is no checksum in RC-5. It polls STATUS to keep the TX FIFO fed and
  to know when the last frame has gone.

## Choices (decided alone, with reasons)

- **Signal level**: the line is an IR receiver module's output (active low:
  low = 36 kHz burst present), the decoder's default polarity. No carrier is
  generated; the sigrok decoder reads the demodulated envelope only.
- **Extended RC-5** (`protocol=extended`): commands 0-127, S2 carries the
  inverted command bit 6. Standard RC-5 frames are the subset with S2 = 1, so
  this checks more of each frame. The judged class is `command`, which per
  frame shows `CMD[6]#: <S2>` (S2 is class 6 in extended mode) and
  `Command: <c> (<name>)`. The name depends on the address (VCR table for
  systems 5 and 6), so the address bits are exercised too. The name tables
  are copied from the decoder's lists.py into attempt.py (attempt.py must not
  read decoder/ at run time).
- **Messages**: 8 frames, address 0-31 and command 0-127 from rng; the toggle
  bit starts random and flips every frame (a new key press each time).
- **Inter-frame gap**: only ~4 half-bits of idle before each frame (plus
  the time the host takes), much shorter than a real remote's 113.8 ms
  repeat period. Reason: simulation time (the model plus the stand-in
  decoder run at roughly 50-60 k clocks/s; one frame is already 1.25 M
  clocks). The decoder only needs > 2.5 half-bits (below); a real remote's
  longer gap would be one more delay loop (`set y`, `jmp y--`).
- **Why the lead-in idle is needed at all** (decoder behaviour, not the
  manual): `ir_rc5` waits on levels (`'l'`/`'h'`), not edges, and after 14
  bits goes back to IDLE. When a frame's last bit is 1, the line's return
  to idle is a rising edge that the decoder takes as a new start bit. It
  only recovers if the next frame's first edge (mid S1) is an "invalid
  distance" (> 2.5 half-bits) away: then it resets and, because its wanted
  level is already present, restarts on that very edge. The same mechanism
  absorbs the trace starting low (pin 12 is 0 until the host's PIN_SET).
  4 half-bits of idle before each S1 guarantees this for every frame.

## What was hard, missing or unclear in the manual

- Nothing in the manual blocked this protocol; it needs only `out`, `mov
  pins`, `set pins` and delayed loops. `mov pins, ~x` with OUT_COUNT = 1 (the
  inverted low bit) is implied by isa.md section 3 ("MOV destinations and
  ops": PINS writes OUT_COUNT bits) rather than stated as an idiom.
- isa.md section 3 says delay is 0-31 "with no side-set"; with CLKDIV up to
  16 bits it was not stated how wide CLKDIV is (table "Engine block offsets"
  lists CLKDIV without a field width). I assumed 16 bits (1388 fits anyway).
- isa.md section 1 / "Reset strap": the bench starts pin 12 low, so the
  trace begins low before the host sets the idle level. Worth knowing for
  any idle-high protocol; the strap is not reachable from attempt.py.
- programming.md: "Host side" shows `config_writes`, but the bench's
  `status()` STATUS layout (TX level in [7:5], STALLED in [11]) is only in
  isa.md's engine-block table; I used it to detect "last frame sent".
- Performance, not the manual: a full 8-frame run takes several minutes in
  the Python model at 50 MHz.
