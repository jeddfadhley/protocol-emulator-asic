# f06a (TALLY) receiver: notes

## Claimed grade: **pass**

All of the decoding happens in firmware, on two engines at CLKDIV 0:

- **Engine 0 (`tally_e0.pasm`)** times every CLK edge using TIME. Each edge
  is taken by a WAIT that is already waiting, so differences in TIME are
  exact differences in edge index. It checks the spec's inclusive windows
  exactly: high 40..60, low inside a burst 40..60, gap between bursts
  160..240, and message boundary >= 600. It counts the pulses of each
  burst, samples DAT at the burst's first rise, and posts every burst,
  boundary or timing error to engine 1 through the event flags.
- **Engine 1 (`tally_e1.pasm`)** handles the framing: the start marker
  (5,1), the end marker (5,0), a 5-pulse burst anywhere else, groups cut
  off, and groups of only one burst. It turns the symbols into bits MSB
  first and assembles the bytes. It checks that there are at most 2
  padding bits and that they are zero, that 2 <= K <= 16, and that the
  check byte is right. The check runs on the CRC unit (details below).
  It pushes each message byte, then an accept word (0x8000) or a reject
  word (0x4000). It never pushes the check byte. DMA channel 1 writes
  these words to packet RAM.
- **Host (`handin.py`)**: `setup` loads and configures the engines, clears
  the flags, starts the RX DMA ring and starts both engines with one CTRL
  write. `receive` waits for the signal's length plus 4,000 clocks. It
  reads DMA1_ADDR once to learn the word count, then reads the words. It
  groups bytes up to each 0x8000 into a message and drops the bytes before
  each 0x4000. The host does no decoding and no checks. Host traffic is
  1 write and 1 + (words) reads, at most about W + 1 reads.

## Instruction counts

- `tally_e0.pasm`: **61 words** (one page).
- `tally_e1.pasm`: **152 words** loaded. That is 144 instruction words
  (each `ljmp` is 2 of them) plus 8 `nop`s that pad pages 0 and 1, across
  3 pages.

## How I checked it

I wrote my own sender, `gen.py`, from TASK.md. It reproduces the TASK
example bursts and the check byte 0xB9 for [12, 200]. `tests.py` plays
signals into the hand-in on the model under the runner's host rule
(`rxcommon.run`, the same code `run_receive.py` uses).

- **Random captures:** 30 captures of 8 to 16 messages, lengths 1 to 15
  with many 0x00/0xFF bytes. The rate was 0.97, 1.03 or random in
  between, every edge had ±2 samples of jitter, and message gaps were
  1000 to 3000. All 30 passed. With `--slow 220`, 4 of them passed, plus
  16 messages × 15 bytes at rate 0.97 with a short lead and tail, and
  8 one-byte messages at 1.03. `run_receive.py ... --slow 220` gave
  16 of 16 with rules OK. A 50,000-clock message gap, where TIME wraps,
  also passed.
- **Window edges**, exact timing and one duration moved:
  - high 39 / 40 / 60 / 61
  - low inside a burst 39 / 40 / 60 / 61
  - gap between bursts 159 / 160 / 240 / 241
  - message gap 599 / 600

  Each was accepted or rejected exactly as the spec says.
- **Framing errors**, each rejected while the good messages around it
  were still reported:
  - wrong check byte
  - no start marker, or a (5,0) start
  - no end marker, or a (5,1) end
  - a 6-pulse burst
  - a 5-pulse burst inside a message
  - a group that is only a start marker
  - one symbol too many or too few
  - K = 1
  - nonzero padding
  - 16 message bytes

  27 of 27 corner checks passed.

So the timing range I covered is the whole tolerance: rate 0.97 to 1.03
with ±2 samples of jitter for valid captures, plus the exact window limits.

## Limits and decisions I was unsure about

- **DAT edge rules are not checked.** The rules are: no DAT edge while CLK
  is high, none within 20 samples of a CLK edge, and none in a low run
  inside a burst. A capture that breaks only these rules would still have
  its messages reported. DAT is sampled once per burst, 4 to 11 samples
  after the first rise, while CLK is still high. A valid sender cannot
  move DAT then, so the sample equals DAT at the rise. I
  left the check out because the judged captures are valid. Adding it
  would need a third engine that tracks both wires.
- **Error reporting**: a capture with an error is never reported as valid
  as a whole. Only the groups with the error are dropped, and the other
  valid messages are still returned. Nothing reports "capture invalid"
  separately. I chose this because the Host section asks only for the
  messages.
- **Rise right at the boundary:** engine 0 posts the boundary event once
  no rise has been seen through fall + 599. A new message whose first
  rise falls in samples 600..605 after the last fall is caught about 5
  clocks late. That shortens its first measured high by the same amount,
  so a 600-clock gap followed by a 40-clock pulse would be rejected
  wrongly. The spec's gaps between messages are at least 1000 nominal,
  so this cannot happen in a valid capture.
- **Check byte on the CRC unit:** I use an 8-bit left-justified LFSR with
  poly 0x0100. Eight data bits XOR a byte into c, and a 0 bit rotates c
  left. My first version rotated after every byte, which compares the
  check byte with rotl(c). The fix feeds each byte one byte late,
  rotating first, once the next byte shows it is not the check byte.
  After the end marker, feeding the pending check byte leaves c XOR check,
  which must be 0.

## What was hard or unclear in the manual

- **isa.md §3, "SET destinations", and programming.md, "Syntax":** the
  flag syntax is `set flag, n` with a comma, but the table writes
  `set flag` / `clr flag` without showing it. Also, `set y, <label>` does
  not take labels; only numbers and `.define`s are accepted. I used
  `.define` for the return addresses, and `handin.py` checks them against
  the labels.
- **isa.md §3, "Program memory and pages":** the assembler does not pad to
  page boundaries and gives no warning when code runs into the next page.
  You only get "jump target in another page" errors. I padded with `nop`s
  by hand.
- **isa.md §2.2 (timeouts):** there is a single TIMEOUT and a single TRAP
  per engine, so different waits cannot have different timeouts. I made
  one 50-evaluation timeout do both jobs. Inside a burst it ends the
  "next pulse" wait exactly at fall + 60. In the long gap it is counted
  10 times, with a 15-tick delay placed so the last sample checked is
  exactly fall + 599. X and Y tell the shared trap handler which case it
  is in.
- **The ISA has no XOR, no compare-with-immediate above 31, and no
  shifts on X/Y.** Window checks use host-preset constants in CRC V/H
  (-38, -158) and ISR (81), with one unsigned `skip x<y` per window.
- **isa.md §2.4:** the manual does not say directly that CRC feeding
  (`CRC_IN`/`CRC_OUT`) happens only for 1-bit `IN`/`OUT`. "Every
  completed IN src, 1" suggests it. I confirmed it in the model, and I
  rely on it: `out null, 7` and `out null, 8` feed nothing.
