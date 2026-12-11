# SWIM host (WOTF) on Chronium — notes

## Claimed grade: **pass**

The firmware makes all of the signalling: the entry sequence, waiting for the
target's synchronization frame, every bit of every frame (start bit, data
bits, the even parity bit, which it computes itself), waiting for each
acknowledge, and the gaps between frames. The host only pushes the message's
fields, one byte per FIFO word, in this order: `N = len(D)`, `addr[23:16]`,
`addr[15:8]`, `addr[7:0]`, `D[0..N-1]`. That is 4 + N words per message
against a limit of ceil((24 + 8N)/8) + 4 = N + 7. `finish()` only reads
(STATUS and PC0) and writes nothing.

## Programs

| File | Engine | Words (instructions) |
|---|---|---|
| `swim.pasm` | engine 0, CLKDIV 0, pin 0 open drain (PIN_OUT = 0, only `pindirs` moves) | 64 (exactly one page) |

Configuration (set in `setup()`): OUT/SET/IN base 0, OUT/SET count 1,
no autopull, PULL_THRESH 16, `SHIFT.CRC_OUT` with `CRCPOLY = 0x8000`. With
that polynomial, and with CRC cleared at the start of each frame, CRC[15] is
the running XOR of the bits that `out x, 1` sends. That gives the parity
bit. The start bit (0) also goes through the same loop, and a 0 does not
change the XOR.

Timing at CLKDIV 0 (1 tick = 1 clock):
- **Entry:** low for 1,026 clocks (≥ 800). Then 4 × (high 24,610 / low
  24,611), within 25,000 ± 5 %. Then 4 × (high 12,306 / low 12,307), within
  12,500 ± 5 %. Then the line is released. The firmware waits for the sync
  frame to fall and then rise, and adds 16 clocks.
- **Bit:** 138 clocks. The line falls at t = 0. A 1 releases at t = 13
  (low 13, high 125). A 0 releases at t = 125 (low 125, high 13). Every part
  is inside 119..131 or 12..13.
- **Frame:** the bits run back to back, with no gap. After the parity bit's
  release the firmware waits for the ACK to fall and then rise. It adds
  129 clocks plus the dispatch time before the next start bit.

## How I checked the waveform

`check_swim.py` (in this folder) runs `handin.py` through the same
`r5common.run` that `stranger/kit/run_handin.py` and the judge use, so the
host-word rule is the same. It attaches a SWIM target model to pin 0, written
from TASK.md's "The other side":
- the sync frame comes 500 clocks after a valid entry and lasts 800 clocks;
- a bit is read as 1 if its low part is under 11 SWIM clocks;
- the ACK comes at max(parity fall + 138, rise + 12) and lasts 12 clocks,
  or 125 clocks (NACK) on a bad start bit, parity or command;
- a low longer than 64 SWIM clocks resets the frame receiver.

The checker also has an independent decoder of the recorded line. It checks
every limit in TASK.md's "Timing limits": the entry lengths, the sync frame,
the low and high part of every bit (the parity bit's high part excepted),
the ≥ 12 clocks after sync, the ≥ 131 clocks after each ACK fall, and that
every ACK is a 12-clock ACK. It also decodes the commands (0b010, N, the
address, the data) and compares them with the messages that were sent.

Results:
- Seed 1: 10 messages, including a 255-byte message, addresses 0 and
  0xFFFFFF, and data 0x00 and 0xFF.
- Seed 7: 12 messages.
- Both runs: host rule OK, no target NACK, no decoder problem, and the
  decoded messages equal the sent ones.
- Measured: low parts {13, 125}, high parts {13, 125}. The first frame is
  29 clocks after the sync frame (≥ 12). The tightest frame start is 152
  clocks after an ACK fall (≥ 131).

`run_handin.py` has no target model, so in that run the firmware does the
entry correctly (same edges as above) and then waits for a sync frame that
never comes. That is expected.

## What was hard, missing or unclear in the manual

- **isa.md §1 "Input synchronizer"** together with open drain. After the
  engine releases the line, a `wait 0 pin` that comes right after it still
  sees the engine's own low for 2 more clocks. My first version therefore
  skipped the sync frame: the line looked low at once, and the frame was
  sent into the target's sync low. My target model caught this. The fix is
  `set pindirs, 0 [3]` before each wait on the line. The section states the
  delay, but the open-drain tip (programming.md "Tips") would be the place to
  warn about it.
- **No call/return.** isa.md §3 has `mov pc` and `out pc`, but there is no
  link register. To share one frame routine I used event flag 0 to mark "the
  command frame was just sent" and Y to count the frames left. I fitted the
  program into 64 words so that it needed no `ljmp`.
- **isa.md §2.3:** "every completed `OUT dst, 1` feeds its bit". It does not
  say outright that `out null, 12` (n > 1) does **not** feed the CRC. I
  relied on that reading, and the model agrees (it feeds only when n == 1).
- **isa.md §3 MOV:** it does not say whether `mov y, osr` leaves the OSR
  count alone. I assumed it does (only OSR as a destination resets the
  count), and the model agrees.
- **isa.md §3 "Pin writes":** I assumed that `set pindirs` and
  `mov pindirs` reach the pad on the same edge. The model confirms it
  (13 and 125 exactly).
- programming.md refers to `sw/programs/` and other files that are not here,
  as the task warned.

## Decisions I made unsure

- **Bit period:** 138 clocks (13 + 125), not the nominal 137.5, so that
  every part is a whole number of clocks. This is +0.36 %, and every part is
  inside the limits.
- **Entry:** the first low is 1,026 clocks (~20.5 µs). Every half period is
  about 1.6 % short of nominal, well inside ±5 %.
- **Between frames:** I assume the gap may be any length of idle high.
  TASK.md gives only minimums, and SWIM has no inter-frame timeout. A frame
  waits for its host word before it starts, so the host can never make a
  gap appear inside a frame.
- **Host words:** one byte per word, with the address split into 3 bytes.
  TASK.md allows "split into bytes or words as you like".
- **`finish()`** returns when the TX FIFO is empty and engine 0 is stalled
  on `pull` at `idle`. That happens only after the last ACK plus the
  post-ACK delay.
