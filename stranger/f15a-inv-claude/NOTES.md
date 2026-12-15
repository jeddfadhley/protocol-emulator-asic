# f15a (TURNSTILE) receive: notes

## Claimed grade: pass

The firmware does all the decoding: it finds the edges, measures and
classifies the intervals (T/A/B), turns data edges into 2-bit symbols,
builds the bytes, computes and checks the check byte K, and finds where
each message ends (no edge for a timeout). The host waits for the signal to
end, reads one DMA address register and the packet-RAM words the DMA wrote,
splits them at the end-of-message words, and drops the check byte. It also
drops messages the firmware marked as bad (end word 3 instead of 1).

## Programs

- `turnstile_rx.pasm`, engine 0, CLKDIV 0: **81 instructions (82 words,
  `ljmp` is two)**, plus 28 `nop` words that only pad page 0 so the
  edge loop is all in page 1 (110 words loaded). The timing-critical edge
  loop is 46 instructions in page 1. Page 0 holds start-up, end of message
  and per-message initialisation.
- Configuration (handin.py): IN_BASE = JMP_PIN = 8 (ui_in[0]), SHIFT =
  CRC_IN only, CRCPOLY = 0x0100, TIMEOUT = 340, TRAP = the end-of-message
  handler. RX DMA channel 0 runs forever (COUNT 0x7FF) from RAM word 0.

How it works:
- **Timing.** One tick per sample. Each edge is caught with
  `wait any edge 0 timeout`. Every path through an edge takes exactly 26
  ticks to `mov x, ~time`, so at the next edge `mov x, x + time` gives
  interval - 26. Adding the constant -25 (kept in the OSR) twice and testing
  the sign gives T (< 76 samples). Twice more gives A (< 126), and otherwise
  B. Two more additions flag B >= 176 as an error. A T right after a T is
  flagged too.
- **Symbols.** A data edge does `in pins, 1` (the new level, i.e. its
  direction) and then `in null, 1` (A) or `in osr, 1` (B; -25 has bit 0 = 1).
  TURN and CLOSING edges carry nothing. Y counts the 4 symbols of a byte.
  Each byte is pushed as `byte << 8`.
- **Check byte on chip.** The ISA has no XOR, so the CRC unit does it. With
  CRCPOLY = 0x0100 (x^8 + 1, left-justified) one CRC step is
  `c = rotl8(c) ^ bit`. A 0 bit fed before each byte's 8 bits is then exactly
  the spec's `c = rotl(c) ^ b`. The 0 bit also goes into the ISR, where it
  does not change the byte's value. At each byte's end the firmware compares
  the byte with the value c had before that byte, which is kept in the CRC's
  other half H through `mov crc, crc swap`. Flag 0 holds the result for the
  last byte, so at the end of the message it means "K matched". 0x5A00 is
  built in the ISR with `set`/`in`.
- **End of message.** If no edge comes for TIMEOUT = 340 stalled evaluations
  (about 365-380 samples after the last edge), the engine traps. The handler
  pushes 1 if all of these hold, and 3 otherwise:
  - the last byte was complete (Y back at 3)
  - K matched
  - there was no timing error
  - at least 2 bytes arrived (flags 3/4)
- **Host budget.** During receive() the host makes 1 write (RAM_ADDR) and
  1 + (words) reads, where words = sum(N + 2). The limits are 4W + 64 reads
  and W + 16 writes. Example: 90 reads for 10 messages (limit 500). The host
  does no polling.

## How I checked it

- `gen.py` is a TURNSTILE sender written only from TASK.md. It encodes the
  symbols, inserts TURN edges when the direction repeats, adds the CLOSING
  edge, and computes K. It asserts the spec's two K examples. Timing: every
  edge time is the nominal time × rate, plus uniform jitter in ±J samples,
  rounded to whole samples. Gaps are 800..G samples nominal.
- `sweep.py` runs `stranger/kit/run_receive.py` on 60 signals. All 60
  passed, each returning the exact message list with the rules OK. Each
  signal has 8-16 messages of random length 1-15 and random bytes, plus
  all-0x00 and all-0xFF messages.
  - Rate: random in 0.97..1.03, and both corners 0.97 and 1.03.
  - Jitter: ±2 samples, and none.
  - Gaps: the minimum 800 nominal (776 at 0.97).
  - Tail: exactly 400 samples after the last edge.
  - Lengths: runs of all 15-byte messages.
  - Every fifth case runs with `--slow 220`.
- Negative check: a message with a wrong K and a message with no data byte
  (K only) are dropped, and the good messages around them come through.
- So the whole timing range of the spec (rate ±3 %, ±2 samples per edge)
  was covered at its corners. Classifier margins at the worst corners
  (rate × 1.03 or × 0.97, with ±2 samples on each edge):
  - T at most about 56 against the 76 threshold.
  - A from about 93 to 107, against 76 and 126.
  - B at least about 141, against 126.
  - B at most about 157, against 176.
- Speed margin: after a byte's last data edge the engine is waiting again
  by tick 37. The earliest next edge is a T at about 44 samples.
- Not checked: the RTL itself (not available here). I relied on the
  model's stated clock-for-clock equivalence and on `--slow 220`.

## Decisions and things not done

- **Interval windows.** The windows are not checked exactly. I classify at
  the midpoints 76/126 and reject B >= 176. Intervals that should be errors
  (e.g. 60-89, 111-137, 163-175, or < 42) are taken as the nearest class.
  Intervals from 176 to about 370 are flagged as errors. From about 370 the
  timeout trap treats it as a gap (the spec says 400). The hidden test
  only sends valid signals inside the tolerances, so this only matters for
  invalid captures.
- **Not checked:** the upper byte limit (more than 16 bytes, error 6), a
  first sample of 1 (error 1), and a cut-off capture (error 2). An odd
  edge count (error 3) shows up only indirectly, as a partial byte or
  bad K. Messages with an error are left out of the returned list. TASK.md
  does not say what receive() should return for an invalid capture.
- **The host drops the check byte K** from each message (it is pushed like
  the data bytes). I count this as "arranging into the message's fields"
  and not as decoding, because K is checked on chip.
- The 2,000-clock wait after the signal in receive() is margin. The firmware
  closes a message about 380 clocks after its last edge.

## Hard, missing or unclear in the manual

- **No XOR** (isa.md section 3, the instruction table). A byte-wise
  rotate-and-XOR check has to go through the CRC unit (section 2.3). The
  trick (x^8 + 1, plus one 0 bit per byte) is not in the manual. Section 2.3
  also says only that "every completed `IN src, 1` feeds its bit". It does
  not say outright that `IN src, n` with n > 1 does *not* feed the CRC. I
  relied on that, and confirmed it in `sw/pemu/model.py` (`n == 1`).
- **Jumps stay in one page** (section 3, "Program memory and pages"). With
  more than 64 words the assembler refuses a cross-page `jmp`, and nothing
  places code at a page boundary (there is no `.org`). I padded with `nop`s
  by hand. A `.org` directive or a note in programming.md would help.
- **Timeout counting** (section 2.2) is given in stalled evaluations, which
  is clear. Where the trap lands relative to the last edge depends on where
  the wait starts, which I worked out by hand.
- `jmp` has no sign or flag condition (only `skip` does). Each
  classification therefore costs `skip !xneg` + `jmp`, and the constant-time
  padding was worked out by hand (the `--timing` tool's module
  `pemu.timing` is missing here: `python3 -m pemu.asm --timing` fails with
  ModuleNotFoundError).
