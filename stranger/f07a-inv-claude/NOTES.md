# f07a TRITOGGLE: sender

## Claimed grade: pass

The firmware does all of the signalling, framing and checks: the CRC-8, the
bit string with its padding, the 3-bit groups, the trit pairs, the end mark,
the homing event, event timing (75 samples) and the silence between frames.
The host pushes only the message: one word with the byte count n, then the
bytes, two per 16-bit FIFO word (first byte in the high half). That is
1 + ceil(n/2) writes per message (the limit is n + 4). `finish()` is not
defined.

## Programs and instruction counts

| File | Engine | Words | Role |
|---|---|---|---|
| `tx_main.pasm` | 0 | 101 words in the image: 87 instructions plus 14 `nop`s that pad page 0, so the trit table starts at word 64 | reads bits, CRC, groups, trit table, event timing, end mark, homing, silence |
| `tx_wire_p.pasm` | 1 | 7 | toggles wire P (uio[0]) on flag 0; while P is high, also on homing flag 4 |
| `tx_wire_q.pasm` | 2 | 5 | toggles wire Q (uio[1]) on flag 1; while Q is high, also on homing flag 5 |

How it works:
- Engine 0 (CLKDIV 0) uses autopull and MSB-first OUT, with `SHIFT.CRC_OUT`
  and CRCPOLY 0x3100 (CRC-8/0x31 left-justified, init 0 from `mov crc, null`).
  Y counts the bits still to send, 8n + 8. When Y == 8 (`skip x!=y`),
  `mov osr, crc` swaps the OSR to the CRC. The CRC's low byte is always 0,
  so the padding zeros come from the same OSR.
- Each bit goes `out x,1` then `in x,1` into the ISR. `in null,1` then
  gives 2v, and `page 1; mov pc, isr` jumps to a table of 8 two-word
  entries. Each entry loads X with the two trits' wire masks. Bits are
  reversed and shifted (`mov x, ::x`, `mov x, x + x`), and `skip !xneg`
  decides each flag in constant time.
- The wires' levels live in the program position of engines 1 and 2 (no
  pin readback). Engine 0 raises flag 0 (P) 3 ticks before flag 1 (Q). The
  P engine waits 3 ticks longer (`nop [2]`), so both wires change on the
  same clock and a B event has zero skew.
- Homing: flags 4 and 5 are seen only by a wire engine whose wire is high
  (`wake flag 4/5` armed only in its high state). So exactly the wires at 1
  toggle, together, and nothing happens if both are 0. Engine 0 then clears
  flags 4 and 5.
- Timing: every event in a frame is 75 samples after the one before. The
  silence from the last event (the homing event, or the second end-mark
  event when L = (0,0)) to the next frame is about 1197 samples (1272 with
  no homing event), plus any wait for the host's next message.

## How I checked the waveform

- `check.py` is my own strict receiver, written from TASK.md's "Receiver
  procedure" and "Errors" (edges, event grouping, frame split at d > 200,
  end mark at an even position, homing rule, m/r rules, CRC). It also
  checks the sender side: spacing 60..150, silence 1000..2000, no skew in
  any B event, and both wires at 0 at the first and last sample. It reads
  the `--trace` file of `stranger/kit/run_tx.py`, from the clock setup()
  returned.
- Message `[43]`: the trace reproduces TASK.md's worked example exactly:
  15 events at 75-sample spacing, P Q P B B P B P B P P P B B B, the same
  levels after each event, and a B homing event. `[0x31,0x32,0x33]` gives
  CRC 0x66.
- `run_tx.py` on `m2.json`: 1, 2, 3 and 16 bytes, all 0x00, all 0xFF, and
  more. Host rule OK, all 8 decode, and every in-frame spacing is exactly 75.
- `stress.py` uses the runner's own harness (`txcommon.run`, same host-word
  rule): 34 runs of 8 to 16 random messages, all decoded with no error or
  warning. It also slows every host access by 220, 250, 400 and 600 idle
  clocks, to mimic SPI on the RTL; those runs all pass too. At 700 clocks
  per access the host falls behind the wire: the firmware stalls mid-frame
  on autopull, which breaks the frame.

## Hard, missing or unclear in the manual; decisions

- **One-wire toggle and a B with both edges in one sample (isa.md §1,
  §3).** There is no XOR, and side-set is not optional: with `.side_set`,
  every instruction must carry a side value (programming.md, "Syntax"). So
  I used three engines and flags. This relies on "every engine reads the
  flags as they were before the clock" (isa.md "Event flags") for the
  latency. I measured it on the model rather than derived it.
- **Reading the wires back:** I did not use `in pins` / `mov x, pins` to
  learn the wire levels. On the RTL bench I could not be sure that
  `uio_in` follows `uio_out`. The level is kept in the program position
  instead.
- **CRC feed (isa.md §2.3):** the text says "every completed `OUT dst, 1`
  feeds its bit". The model feeds only when n == 1, so `out y, 16` for the
  header does not touch the CRC. I read the "1" in the text as the bit
  count.
- **Flag syntax:** programming.md's table writes `set flag <n>`, but the
  assembler wants `set flag, <n>` with a comma.
- **Host speed.** The engine takes one 16-bit word about every 800
  clocks. The host polls STATUS (reads are free) only when its count says
  the FIFO may be full. On the RTL that needs about 2 SPI accesses per
  word, well under 800 clocks. If the host were much slower (~700
  clocks/access), the frame would stall mid-way. I judged that out of
  scope, given TASK.md's "about 220 clocks each".
- **Header word:** the byte count n is a value of the message, so I treat
  it as the host's to give. The firmware turns it into 8n + 8 itself.
