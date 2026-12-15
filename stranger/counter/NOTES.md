# counter on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py counter`):

    counter: PASS  (4928 clocks, decoder counter)

Also checked on 30 other rng seeds with the stand-in decoder: all pass.
The second judge (real sigrok-cli) could not be run in this sandbox:
`sigrok-cli` is not installed (`--export` worked; `pemu.sigrok_cli compare`
failed with FileNotFoundError). So I have not seen its verdict.

## Firmware

`counter_tx.pasm`: 7 instructions, engine 0, CLKDIV 1.

- Each TX FIFO word is N - 1. The firmware makes N edges on DATA (pin 8,
  `uo_out[0]`). It toggles Y and writes it with `mov pins, y`, one edge
  every 4 ticks.
- Then it drives RESET (pin 9, `uo_out[1]`, side-set) low for 4 ticks. The
  falling edge clears the decoder's counters. RESET is high the rest of
  the time, including while the `pull` waits.
- Decoder options: `data_edge=any`, `reset_edge=falling`, everything else
  at its default. The checked class is `edge_count`. Each message decodes
  as "1" ... "N".
- Messages: rng picks 6-12 bursts, each with N from 1 to 40.

## What the host does

The host loads and configures the engine, pushes the N - 1 words and waits.
It computes nothing the protocol needs, and it never writes the pins. The
- 1 is only the usual `jmp x--` loop offset, the same as the X = 7 in
  uart_tx.

## Notes on the manual and my decisions

- programming.md, "Syntax": it does not say whether side-set is driven
  while a `pull` is stalled. isa.md 2.1 does: it is driven on stalled ticks
  but not on delay ticks. Because of that rule I put `side 1` on every
  instruction, so RESET stays high.
- isa.md §2 table says the PC is 6 bits, but §3 "v5 pages" says 9 bits.
  This did not matter for a 7-word program.
- I did not set the reset strap or PIN_SET. Both pins start low, and the
  first tick raises RESET. That rising edge is ignored because only falling
  edges reset. I kept the reset falling edge 4 ticks after the last data
  edge. In `pd.py`, a reset edge and a data edge on the same sample would
  lose the data edge, so the two must not coincide.
- What "messages" means for an edge counter was my choice: one burst of N
  edges followed by a reset. Its decoded text is the running count.
