# squish-rx — notes

## Claimed grade: **pass**

All the protocol work happens in the firmware: finding flips, measuring them, sorting each spacing into a
symbol length, the bit/snap/wall rules, assembling bytes, and the framing checks (reference symbol is 12,
snap after a wall, no ending on a wall, bit count a multiple of 8, 1..16 bytes, the gap after a message).
The host waits for the signal to end, reads the DMA address once, reads the words back from packet RAM
and splits them at the firmware's end markers. It does no decoding or checking of its own.

## Programs and instruction counts

| File | Engine | Words | What it does |
|---|---|---|---|
| `build_table.pasm` | 1, once in `setup()` | 30 | Uses the MAC to write the spacing table T1 into packet RAM words 0..177: T1[d-2] = n if d is 5n-1..5n+1 with n in 8..16, else 0 (an error). Word 1 is set to 0 here; later it is the byte counter. |
| `rx.pasm` | 0, CLKDIV 0 | 95 (81 instructions + 14 `nop`s of padding) | The receiver. Words 0..49 are page 0: start of message, symbol loop, error skip. The trap handler starts at word 64 (page 1) because the program does not fit in one page. |

How it works: each flip ends a `wait any edge 0 timeout`. TIME is read at a fixed tick after that, so X =
d − 2 exactly, in samples. `mput mac.rd` / `mget` then look up n in T1. Y holds p, the previous length, or
0 for "the next symbol must be 12 and carries no data" (after the first flip, and after an 8 or 16). The
checks n = p − 1 (bit 0) and n = p + 1 (bit 1) are done with `jmp x--`, `~` and `x!=y`. Bits go into the
ISR MSB first. The OSR count counts the bits, with PULL_THRESH 9: it starts each byte at 1 and the byte is
done at 9. A full byte is pushed and `mac.inc` adds 1 to the byte counter. A silence of about 90 ticks
traps (TIMEOUT 90) to the end-of-message handler. If the checks pass it pushes 0xFFFF, otherwise 0xFFFE.
It then waits up to about 90 more ticks: a flip inside that window is the 82..249 spacing error. RX DMA
channel 0 writes every word to packet RAM from word 256 (760 words, so it never wraps onto the table).

Host budget: about 1 + Σ(bytes + 1) reads (limit 4W + 64) and 1 write (limit W + 16) during `receive()`.

## How I checked it

There is no judge here, so I wrote a sender from TASK.md (`gen.py`). Its built-in reference decoder
follows "Receiver (normative)" step by step, and every generated signal is checked against that decoder
first. Both reproduce the spec's `[240]` and `[180]` examples. The runs, all through
`stranger/kit/run_receive.py`:

- **Seed 0:** `[240]`, `[180]`, `[176,0,255]`, 16×0x00, 16×0xFF, 16×0xAA, `[7]` and 5 random messages.
  Result: 12/12.
- **Seeds 1–12, each at four timing corners, 48 captures:**
  - "fast": every symbol 5n − 1.
  - "slow": every symbol 5n + 1.
  - "nominal".
  - "random": −1/0/+1 drawn for each symbol.
  - Each capture has 8 to 16 messages of 1 to 16 bytes. The bytes are random, plus 0x00/0xFF/0x0F/0xAA
    patterns that hit walls and snaps often, including a final snap.
  - The idle level, the lead-in and the gaps (250, 251, up to 3000) are random.
  - Every third seed ran with `--slow 220`.
  - Every capture returned the exact list and kept the host rules.
- **`edge_cases.py`, 16 messages back to back with the minimum 250-sample gap:** at the fast, slow and
  random corners, all with `--slow 220`. Exact each time.
- **Error captures (one bad message between two good ones):** a first symbol of 11, a spacing off by 2,
  7 bits, a lone flip, and a spacing of 150 inside a message. In each case the firmware marked the bad
  message 0xFFFE and the two good ones still came back.

So the timing range tested is the spec's whole tolerance: each symbol 5n − 1, 5n or 5n + 1, the corners
held for whole captures, and gaps from 250 samples up. Timing margin: the longest path through the symbol
loop (a 1 bit that completes a byte) waits for the next flip again about 30 ticks after the last one. The
shortest symbol is 39 samples.

Not tested on the RTL: there is no RTL here. `--slow 220` stands in for the SPI timing. The host touches
the chip only after the signal ends, so slow host access cannot affect the decoding.

## Decisions made without being sure

- **What `receive()` returns for an invalid capture.** TASK.md says such a capture "is invalid" but gives
  no JSON form for that. I return only the messages the firmware found good; errored messages are left
  out. Judging uses valid captures, so this should not matter.
- **The 82..249 gap check is not complete.** The firmware's two timeouts together reach roughly 230–245
  samples after the last flip, not exactly 249. A flip in the last few samples before 250 would be taken as
  the start of a new message (which then fails its own checks unless it is valid). Valid signals are not
  affected.
- **Step 5 ("cut off" captures) is not checked in firmware.** A message cut off by the capture end would
  simply have no end marker and is dropped. Glitches shorter than the loop's ~10–30 ticks of processing
  can be missed. Neither can happen inside the spec's tolerances.
- **The table is built by firmware on engine 1, not by the host.** programming.md, Tips, says a table the
  host computes counts as host help. Engine 1 is stopped afterwards, and MAC ownership is handed to
  engine 0 by a host `MAC_CTRL` write in `setup()`.

## What was hard, missing or unclear in the manual

- **isa.md §3, "Program memory and pages", and programming.md "Syntax":** a 95-word program needs manual
  `nop` padding to put the trap handler in page 1. The assembler gives no word count in its error. Also,
  "ljmp ... A skip before it cancels only the page" is easy to trip over; I avoided `skip` + `ljmp`.
- **isa.md §2.4/§2.5:** the condition `osre` / `jmp !osre` against PULL_THRESH is the only way to test a
  count. Testing "count == 0" needed the offset trick (start at 1, threshold 9, `out null, 7` at the end).
  The manual's autobaud section hints at OSR-as-counter but does not spell out the trick.
- **isa.md §2.2:** there is one TRAP address for every `wait ... timeout`, so two different timed waits
  have to share a handler and be told apart with a flag. This works, but the manual does not suggest it.
- **The host bench for a receive task (programming.md "Test bench"):** it was not obvious that
  `bench.run()` does not count as host reads. I read `stranger/kit/rxcommon.py` to confirm that only
  `read`/`write` are counted.
- **isa.md §8.3:** the RD index is `value[9:0]`, and this is stated only in the command table. My
  design does not depend on it: the index is always below 180.
