# stepper_motor (STEP/DIR) hand-in

## Claimed grade: pass

The firmware makes every STEP pulse and every DIR change. For each message the
host pushes one word, the move `n` as a 16-bit two's-complement number (the
message as given). It sends nothing else: no pulse counts, levels or timing.
It uses 1 write per message (the limit is 6) and 0 in finish().

## Programs

- `stepdir.pasm`: **13 instructions** on engine 0, CLKDIV 9 (one tick is
  10 clocks, 200 ns). STEP is side-set (pin 8) and DIR is `set pins` (pin 9).
  - `pull`, then `mov x, osr`.
  - `skip xneg` + `jmp pos` branches on the sign.
  - Negative moves: `mov x, ~x` gives |n|-1. Positive moves: `jmp x--` to
    the next instruction gives n-1.
  - DIR is set, then held for 5 ticks (1 us) before the first rising edge.
  - Pulse loop: 25 ticks high (5 us) and 25 ticks low (5 us), with
    `jmp x--` closing the loop. That makes 100 kHz inside a move.
  - Between moves STEP stays low longer, by about 6 ticks plus however long
    the `pull` waits.

## Timing against TASK.md (at 50 MHz)

| Limit | Required | This firmware |
|---|---|---|
| t_WH | >= 95 clk | 250 clk |
| t_WL | >= 95 clk | 250 clk (350+ between moves) |
| rising edge to rising edge | >= 200 clk | 500 clk (about 600 between moves) |
| DIR setup | >= 33 clk | 50 clk (DIR set 5 ticks before the rise) |
| DIR hold | >= 33 clk | DIR changes only at the start of the next move, at least 250 + 30 clk after the last rise |

## How I checked it

- `check.py` (in this folder) is my own decoder of the `run_handin.py
  --trace` output, written from TASK.md. It finds the STEP rising and
  falling edges and the DIR changes, then checks:
  - the DIR level at each rising edge against the expected per-step
    sequence from the messages;
  - the final position;
  - high, low and period minimums;
  - no DIR change within 33 clocks of any rising edge;
  - STEP low at the end.
- Test run: 32 messages, including -37, 1023, -1023, ±1 and ±2, alternating
  ±1 moves (DIR reversing every pulse), and random moves.
  - Result: 6310 rising edges, all matching; high 250, low 250 to 350,
    period 500 to 600 clocks; closest DIR change to a rising edge 50 clocks;
    host rule OK.
  - Total time: within 0.1% of the 100 kHz time.
- finish() polls STATUS and PC0, which are reads only. It returns when the TX
  FIFO is empty and the engine is stalled at its `pull` (PC 0). By then the
  last pulse's low time has completed.

## Manual: unclear points and decisions

- `docs/isa.md` §3 "Instruction encoding": the side-set and delay field.
  With `.side_set 1` the delay maximum is 15. I used CLKDIV 9 instead of
  long delay chains.
- `docs/isa.md` §2.1 says side-set is driven on stalled ticks. So the
  `pull` carries `side 0`, which keeps STEP low while the engine waits for
  a move.
- Pins 8-9 are `uo_out` and always driven (§1). I still clear them with
  PIN_CLR in setup, in case the reset strap left them high. The PIN_OE
  write is harmless.
- The manual does not say how a host should wait for room in the TX FIFO.
  I poll STATUS[7:5] (reads are free) before each push, so no word is
  dropped by TX_OVERFLOW.
- Decision: I chose two's complement as "the field as given" rather than
  splitting sign and magnitude, because the firmware gets both cheaply
  (`skip xneg`, `mov x, ~x`).
- I checked on the model only. TASK.md says the model matches the RTL
  clock for clock.
