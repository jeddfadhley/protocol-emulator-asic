# graycode (quadrature encoder output) — notes

## Claimed grade: pass

The host computes nothing. Each send() makes one host write: the message as
a 16-bit two's-complement word, pushed to engine 0's TX FIFO. The limit is 6.
send() only reads STATUS (free) to wait while the 4-word FIFO is full.
finish() makes no writes. It polls STATUS and PC0 until the TX FIFO is
empty and the engine is stalled on one of its four `pull` instructions, so
the last move has been made and the lines hold the final state.

The firmware does all of the signalling: it decodes the sign and size,
chooses which line moves, and times each edge.

## Programs and instruction counts

- `graycode.pasm`: **56 instructions** on engine 0, at origin 0, CLKDIV 49
  (one tick = 50 clocks = 1 µs). SET_BASE 8 and SET_COUNT 2, so bit 0 is
  A (pin 8) and bit 1 is B (pin 9).
- The program has four 14-word blocks, one for each position mod 4. The PC
  holds the state, so the position is never kept in a register.
- Each block does the following:
  - `pull`, then `mov x, osr`.
  - `out y, 1` puts the sign bit in Y.
  - With `skip xneg`/`skip !xneg`, X becomes n-1 for a positive move and
    `~x` = |n|-1 for a negative one.
  - Two step paths, forward and backward: `set pins, G [17]` then
    `jmp x--, step<next>`, then `jmp idle<next>` at the end of the move.
- Each count takes exactly 20 ticks: `jmp !y` (1) + `set [17]` (18) +
  `jmp x--` (1). That is 1000 clocks, 20 µs, the nominal rate. Both
  direction paths take the same time.
- After the last edge of a move, the gap to the next move's first edge is
  2150 clocks when the next word is already queued. This comes from 18
  ticks of delay, the jump, the parse, and a deliberate `[15]` after the
  pull (below).
- Gray mapping, with the pin value = A | B<<1: position 0→0, 1→1 (A only),
  2→3, 3→2 (B only). +1 count is 00→10→11→01 (A,B), so A leads B.
  `.tmp/gen.py` generates the .pasm; it is a scratch file, not part of
  the hand-in.

## How I checked the waveform

I wrote `check.py` (in this folder) from TASK.md alone. It reads the
`run_handin.py --trace` output and:

- decodes each change of A or B as +1/-1 by the Gray sequence
- requires the list of steps to equal the messages' steps, concatenated
- flags A and B changing on the same clock
- checks the state width: the minimum time between edges, and the time
  before the first edge, must be ≥ 500 clocks
- checks the start at 00 and the end at sum mod 4

Message sets run:

- a: hand-picked, with ±1 reversals, ±255, -37 and so on
- b: 8×(+255) then 8×(−255), 4080 counts
- c: 30 random moves
- d: 60 small moves of ±1..3
- e: a single −1

All pass:

- Every state width is 1000 clocks inside a move and 2150 between moves;
  there are no other values.
- No same-clock changes.
- Final state correct; the host rule is OK in every run.
- The longest set (b) takes 4.10 M clocks, against a limit of 12 M.
- The first edge comes 1271 clocks after the recording starts, in set e.

I have not run on the RTL; the kit only offers the model.

## Manual: what was hard, missing or unclear; decisions

- programming.md "Assembler" documents `python3 -m pemu.asm --timing`, but
  `pemu.timing` is not shipped (ModuleNotFoundError). I counted ticks by
  hand and checked them on the trace instead.
- The manual does not say how the engine's `STATUS.STALLED` and `PC0` are
  best used to tell when a program is "done". I decided on: TX level 0,
  plus STALLED, plus the PC at a `pull` address. The `pull` addresses are
  0/14/28/42, hard-coded in handin.py; the block layout fixes them.
- isa.md 2.1 says STALLED is cleared by a delay tick. With CLKDIV 49, a
  read between ticks shows the last tick, so the check is stable.
- Decision: the host word is the message itself, in two's complement.
  Splitting it into sign and magnitude would also be "fields as given", but
  sending the raw value keeps the host free of any processing. The firmware
  works out the magnitude with skip/`~`.
- Decision: TASK.md requires every state to last ≥ 10 µs from edge to
  edge. I added `[15]` after the pull, so a move's first edge comes at
  least 15 µs after its word arrives. Without it, the first edge of the
  whole recording came at clock 521. That is above 500, but too close if a
  decoder counts the time from the start of the recording to the first
  edge as a state.
- Decision: "Aim for the nominal 20 µs" — every in-move state is exactly
  1000 clocks. The rest between moves is longer, which the limits allow.
- Decision: setup() writes PIN_CLR for pins 8 and 9. This is redundant
  after a reset with the strap low, and it is done before any message
  (setup is allowed to set idle levels).
