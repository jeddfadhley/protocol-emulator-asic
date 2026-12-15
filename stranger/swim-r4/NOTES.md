# SWIM (STM8 Single Wire Interface Module) on PEMU — host side

## Grade claimed: **pass**

Judge's last output line (`python3 stranger/judge.py swim`):

    swim: PASS  (401710 clocks, decoder swim)

I checked 5 more seeds with a scratch script; all passed. The decoder also
shows the enter sequence, the synchronisation frame, every command (WOTF),
byte count, address, parity and ACK, and no NACKs.
I could not run the second judge: `sigrok-cli` is not installed in this
sandbox (`pemu.sigrok_cli compare` fails with FileNotFoundError). The
`--export` step works.

## Programs

| File | Instructions |
|------|-------------:|
| `swim_host.pasm` | 43 words (entry 26, frame loop 17) |

Engine 0, CLKDIV = 5 (one tick = 6 clocks = one SWIM clock at 8.33 MHz),
pin 0 (uio[0]) open drain: PIN_OUT stays 0, the program drives PIN_OE.

What the firmware does:
1. **Entry sequence.** A lead-in low, then 4 periods of 8332 ticks
   (~1.0 kHz) and 4 of 4166 ticks (~2.0 kHz). Rising edges are exactly that far apart,
   because the decoder measures rising edge to rising edge with ±2 samples
   tolerance. The 16-bit delay constant (519) is built in the ISR with
   `set`/`in`, so the host does not supply it.
2. **Wait for the target's sync frame** (`wait 0 pin` / `wait 1 pin`).
3. **Frames**: start bit 0, n data bits MSB first, parity, then release
   and wait for the target's ACK pulse. A bit is 22 SWIM clocks: 0 is
   19 low / 3 high, 1 is 3 low / 19 high. The parity (XOR of the data bits)
   comes from the CRC unit used as a 1-bit LFSR (`crc_poly = 0x8000`,
   `crc_out`, `mov crc, null` per frame, `mov osr, crc` + `out x, 1` to send it).

## What the host does besides feeding data

- It configures the engine (pins, CLKDIV, CRC_OUT and polynomial 0x8000).
- For each frame it pushes one word: `[15:12] = bits-1` (2 for a 3-bit
  command, 7 for a byte), then the data bits MSB first. Choosing the frame
  length is the host's only framing work. The start bit, parity and all
  timing are done on chip. The host computes nothing the protocol needs, so
  this is not a "with host help" grade.
- It waits until the target has sent its sync frame before pushing words.
  Without this, `bench.send`'s polling gives up during the 6.5 ms entry
  sequence. The firmware also waits for the sync on its own.
- **Target stimulus**: `SwimTarget` in attempt.py is a GPIO device model of
  the STM8. It counts the entry pulses and answers with a 128-clock sync
  frame. It parses host frames (command / count / 3 address bytes / data),
  checks the start bit and parity, and pulls the line low for an ACK
  (2 clocks) or a NACK (20 clocks) 24 clocks after each frame's parity bit.
  The scenario raises an error if the target saw anything other than the
  frames sent. Messages: 5-8 WOTF transactions, each with a random 24-bit
  address and 1-8 random bytes from `rng`. The returned texts are the
  data bytes as `0x%02x`, which the decoder shows in `data-write`.

## Hard, missing or unclear; decisions

- **Enter-sequence order.** The decoder's comment says "4 pulses at 2 kHz
  followed by 4 at 1 kHz", but its code expects 4 periods of P and then
  4 of P/2, i.e. 1 kHz first and then 2 kHz (which matches the STM8 spec as
  I remember it). I followed the code. It also measures rising edge to rising edge, so
  every period, including the ones at the two boundaries, had to be counted
  by hand. Comments in the .pasm show the tick sums.
- **Parity definition.** I used the XOR of the data bits, without the
  start bit. The decoder does not check parity, so only my target model
  enforces this.
- **ACK handling.** The firmware waits for the ACK pulse but does not
  sample whether it was an ACK or a NACK, and it does not retransmit.
  The target model never NACKs correct frames, so this does not matter here.
  Real hosts retry after a NACK.
- **Only write-on-the-fly.** ROTF (the target sends data bytes with start
  bit 1, and the host ACKs them) and SRST are not exercised. The graded
  class is `data-write`.
- **Manual (docs/isa.md §3, "MOV destinations").** It says PINS is
  "OUT_COUNT bits at OUT_BASE" but does not say the same for PINDIRS. I checked
  `model.py` to confirm that `mov pindirs` also uses OUT_BASE/OUT_COUNT.
  docs/programming.md says "every instruction must carry a side value"
  with `.side_set`, and isa.md says side-set wins over the instruction's own
  pin write. Together these rule out mixing side-set pindirs with
  `mov pindirs`, so I used no side-set.
- **Manual, CRC_OUT (§2.3).** "every completed `OUT dst, 1` feeds its bit"
  is clear, but it took me a moment to see that `OUT x, 1` counts too (any
  destination), and that `out y, 4` does not. This made the on-chip parity
  easy.
- **Bench API.** `HostApi.send` polls at most 100,000 times (about 300k clocks)
  for FIFO space. This is shorter than the SWIM entry sequence, so the first
  run raised "TX FIFO never drained". This is not in the manual.
- Heredocs fail in this sandbox (no temp file), which is not a manual issue.
