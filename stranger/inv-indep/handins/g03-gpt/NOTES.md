# g03 · Shingle Ring

**Claimed grade — pass** for the full range of four nibbles.

`ring.pasm` assembles to **17 instructions** (words 0–16). Engines 0 and 1
each run a copy. The host packs the four values into one 16-bit word, A in
the low nibble through D in the high nibble. It writes that same word to
each TX FIFO, using 2 of the 6 allowed writes per message. It computes no
characters, check copies or timing.

## Firmware and timing

Y identifies the wire. LEFT shifts the original word LSB first for AB and
CD. RIGHT copies the word to ISR and shifts in its low four bits from OSR
with IN_RIGHT. This rotates the word right by four, giving BC and DA in
transmission order. Thus even the wraparound copy of A comes from the
original value. Both engines use the same eight-bit loop twice, with
autopull off and the OSR empty threshold at 16.

CLKDIV 99 makes one engine tick 100 capture clocks. Both engines start
together. RIGHT sets flag 0 when prepared, then waits on flag 1. LEFT
consumes flag 0 after its own pull and sets flag 1 one tick before its
start. RIGHT completes its wait on LEFT's start tick. The wait's 10 ticks
including delay and a one-tick jump place RIGHT's start 1,100 clocks later.
A late FIFO word can delay the handshake only before the frame starts.

On each wire the start takes two ticks, each OUT and jump takes two, and
the stop SET and jump take four together (stop plus idle). The resulting
starts in capture clocks are 0, 1100, 2200 and 3300. RIGHT's last stop
begins at tick 51. With both FIFOs supplied, the next LEFT start is at
tick 51 + 4 + 10 + 5 + 3 = 73. The last three ticks are RIGHT setting
flag 0, LEFT consuming it and LEFT setting flag 1. This leaves 2,000
clocks after the end of the last stop. No finish routine is needed.
At most one frame is in progress and four more queued per engine when
the final send returns, well within the 100,000-clock tail.

## Waveform checks

Run `python3 stranger/g03/check.py` from the repository root. It uses
`stranger/kit/run_tx.py` with the default tail and checks the host rule.
It masks the trace to bits 0 and 1, checks initial idle, rejects simultaneous
edges and groups changes at gaps of at least 2,000 clocks. It constructs
the four expected 8N1 characters directly from adjacent input values,
including D followed by A, and compares the entire ordered list of
relative edge times and wires for each frame. Since both lines start high,
matching every change also verifies every intervening sample. It checks
the period and final idle. Exact matches give a common scale of 1 with
each frame anchored to its first falling edge.

- The expected edges also matched both lists in the TASK.md example.
- The empty run, 16 mixed messages including repeats and extremes, and
  16 single-bit payloads passed. Each 16-message run took 180,466 clocks.
- A 256-message run of [a,b,15−a,15−b] for every a,b covered every byte
  in every character position. It passed in 1,932,466 clocks. All queued
  frame starts were exactly 7,300 clocks apart.
- Separately I used ModelBench with reads and writes padded to 220 clocks
  each for 16 random messages, then repeated with another 9,801 clocks
  before each RIGHT FIFO write. Both runs passed the edge comparison and
  had both output enables set throughout capture. The extra pauses
  extended only inter-frame idle. I tested on the model only.

## Manual observations and decisions

- In programming.md, “The model in one paragraph” uses engine ticks,
  while TASK.md counts 20 ns samples. I chose a half-cell engine tick
  because it represents the 5½-cell offset exactly.
- The hardest part was aligning the two starts. The cooperation tip in
  programming.md, “Tips”, doesn't spell out a timed handoff. I used
  isa.md §3 “Event flags” (reads see the old flags) and §2.1 “Ticks and
  timing” (delay starts on completion). The successful WAIT counts as
  the first tick of the offset. The measured edges confirmed this.
- For the rotation I combined isa.md §2.4 with §3 “MOV destinations and
  ops”. I took IN_RIGHT to preserve the order of the four inserted bits
  and MOV OSR to restart the shifted-bit count. The single-bit tests
  checked both byte positions. I found no unresolved ambiguity.
