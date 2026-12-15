# OTQ-4 receiver

I claim **pass** for the stated sender and judging range (up to 16
messages, each 1–10 words). All detection, timing, digit recovery, word
assembly, framing and check arithmetic run on chip.

| Engine | Source | Assembled 16-bit instructions |
| --- | --- | ---: |
| 0 | `edges.pasm` | 512 |
| 1 | `receive.pasm` | 127 |
| 2 | unused | 0 |

These are `len(assemble_file(...))`, including page padding and both words
of each `ljmp`. `make_edges.py` generates the repetitive tables. The
hand-in loads the included assembly directly.

## How it works

Both engines tick every chip clock. Take t to be when engine 0 first
sees a change, two ticks after the input sample.

* Engine 0 encodes the previous four-bit level in the PC. Each of eight
  pages has two 16-way tables, one indexed by pins and one by inverted
  pins. Only the entry for the expected level jumps to itself. This tests
  every clock while waiting, even when P alone changes. The line decoder
  is enabled with zero phase increment to hold pins 12 and 13 at zero in
  the engine's view. This keeps SPI out of the six-bit PC index.
* Any mismatch takes the same path. Flag 4 becomes visible at t+3, flag
  0 at t+8. Both engines latch the group at t+12. Engine 0 resumes
  sampling by t+22, ahead of the next possible event. Engine 1 uses
  the old and new nibbles to index a fixed 256-word XOR/parity table
  loaded at setup. Zero means an illegal mask. Otherwise the low three
  bits go into the partial word, most significant digit first.
* The next WAIT sees flag 0 through t+66 inclusive, so d=58 still
  succeeds. The TIME subtraction gives d−12 modulo 65536, compared
  against 30 for the d=42 lower bound. On timeout, the group count must
  be a multiple of four and levels zero. Flag 4 at t+252 catches gaps
  through d=249. The next WAIT is ready at t+258, exactly in time for
  d=250. Waiting in idle has no upper limit.
* RX DMA stores complete 12-bit groups and a delimiter per frame in
  RAM starting at 256, at most 16 × 12 = 192 words. The host reverses
  DMA over that same extent after the capture. Engine 1 keeps one word
  of lookahead to recognize the check/closing group. It counts payload
  words, computes each check step with the MAC and repeated subtraction
  of 509, and compares the final residue with the trailer's high nine
  bits. At most 11 subtractions per digit include the overshoot.
  The host allows 240 ticks per buffered word plus 64 for replay.
* The firmware writes the output stream over the old table, with
  0xffff between messages and 0xfffe at the end. The host checks status
  and collects the resulting lists. With N payload words and K messages
  it uses N + K + 4 reads and 7 writes during receive. No access to
  sampled pins or intermediate word contents is needed.

## Checks

From the repository root, for example,

```sh
python3 stranger/f08a/sender.py tight 1
python3 stranger/kit/run_receive.py f08a stranger/f08a/SIGNAL.txt stranger/f08a/MSGS.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f08a/check.py
```

`sender.py` uses octal strings, the specified recurrence, an explicit
mask list and independently scheduled per-wire flips. I ran the supplied
runner with seed 1 and randomized SRAM initialization (`PEMU_MEMINIT=random:31`).
All returned the exact lists with rules OK.

| Mode | Timing | Result |
| --- | --- | --- |
| example | TASK example starting at 1200 | 1/1 |
| fast, slow | scale 0.95 and 1.05, independent ±2 jitter, scaled gaps 285 and 840 | 16/16 each |
| random | random scale, jitter and gaps, all word counts | 16/16 |
| tight, wide | spacing 42 and 58, spread up to 12, gap 250, first event at 1, tail 250 | 16/16 each |

The four fixed corners each carry 160 payload words. The tight case
visits all 128 combinations of previous level and legal toggle mask.
I also ran tight and random with `--slow 220`. Tight used 180/1280 reads
and 7/320 writes in 331113 total clocks, random 108/860 and 7/215 in
292062 clocks.

`check.py` uses the kit's playback and guard, including for all-idle
input which the CLI does not accept. It toggles unrelated upper inputs.
It passed all integer spacings 42–58, spreads 0–12, residues 0, 1 and
508, an in-frame TIME wrap, a gap longer than 65536 and an idle capture.
It saw errors for intervals 41 and 59, gap 249, spread 13, nonzero
initial/final levels, even masks, short, partial and overlong frames,
a wrong check with legal closing levels, and a 249-sample tail. Tail
249 failed and 250 passed with both zero and 220 clocks of extra host
delay. A separate model test with a 220-clock transaction committing
before its return also passed at tail 250. I had no RTL run.

## Decisions and manual feedback

* TASK's sender never toggles a wire twice within 25 samples. This
  makes the net level change through t+12 exactly the set of edges.
  I used that guarantee. On arbitrary malformed inputs that break it,
  two edges on one wire can cancel inside the window and escape detection.
  The 12-clock spread tests go beyond the sender's stated 4-clock skew
  to exercise the receiver's inclusive grouping rule.
* TASK gives no error return format. Firmware latches flag 7 and the
  host reports a ValueError. The kit holds sample zero throughout setup,
  so firmware checks it there. I used the kit's `info["clocks"]`, which
  already includes its 2000-clock lead.
* ISA §1, §2.6 and §3 (Program memory and pages) have the pieces for
  the indirect jump, but it was hard to tell how to isolate the extra
  two PC bits. §2.6 says zero BITINC delivers nothing. I checked the
  reset levels of RX_BIT and RX_CLK in `pemu.model.Line` because the
  decoder's output reset values were unclear there. A four-pin example
  in Programming Chronium's Tips would help. The single-pin edge WAIT
  cannot by itself detect the first edge across all four wires.
* ISA §2.2 and §3 (Event flags) specify timeout and flag visibility
  precisely. Counting both offsets and the two-word page jumps was
  the hardest part of arranging a new frame exactly 250 ticks later.
* ISA §4 specifies the bus strobe, but Programming Chronium's Host side
  does not specify an exact bench end-of-capture indication. Playback
  holds the last level indefinitely. I send flag 1 at the capture end
  adjusted for one bench drive cycle, two synchronizer clocks and four
  ticks to the firmware's tail test at t+254. The parallel ModelBench
  commits on the last clock, so I measure a flag write including any
  pre-delay. For SPI I advance by only the guaranteed 23 full SCK
  periods at eight clocks each. This protects the shortest legal tail.
  If the SPI strobe comes later, an invalid capture short by up to that
  extra latency can escape the cutoff check. The actual SPI offset is
  unverified.
