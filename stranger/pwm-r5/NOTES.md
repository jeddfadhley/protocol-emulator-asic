# PWM fan-control transmitter: notes

## Claimed grade: pass

The firmware makes every edge. The host does no protocol work: per message
it pushes **one** word, `(duty << 8) | cycles` (the two fields as given,
packed into two bytes; the budget is ceil(14/8) + 4 = 6). Before each push it
reads STATUS (reads are free) and waits until the TX FIFO has room. The
duty-to-clocks scaling, the period, the period count and the move to the
next message all happen in firmware. finish() only reads STATUS and PC0
until the engine is stalled at its `pull` with an empty FIFO, which happens
only after the final rising edge.

## Design

- Engine 0, CLKDIV 0 (1 tick = 1 clock = 20 ns), SET_BASE = 8 (pin 8 =
  uo_out[0]), SET_COUNT = 1. Edges come from `set pins`, not side-set, so
  the delay field has its full 0..31 range.
- Period = 2000 clocks = 25.000 kHz, the spec's target, inside 1786..2380.
  A period is 100 "units" of 20 clocks. High = d units = 20·d clocks, so
  high/period = d/100 exactly for every d from 1 to 99.
- High phase: a 19-clock prefix, then d−1 loop units of 20 clocks
  (`jmp !x` + `jmp x-- [18]`), then 1 clock for the exiting `jmp !x`. That
  is 20·d. The loop tests before it counts, so d = 1 works with no units.
- Low phase: an 18-clock prefix, then 99−d units of 20 clocks
  (`jmp x!=y` + `jmp x-- [18]`), then 2 clocks (the exit and `jmp period`).
  That is 20·(100−d). X counts down from ~(d+1) to Y = ~100, so the
  firmware never needs to compute 100 − d. d = 99 works with no units.
- The constant 100 is built in firmware (`set x,25`, `mov isr,x`,
  `in null,2`). Y = ~100. ISR = d. CRC (with CRC feeding off) holds the
  periods left in the message.
- Every rising edge is the `set pins, 1` at `period`. If no periods are
  left, the same path goes to `newmsg`: `pull`, unpack, reload. That path is
  padded to the same 19-clock high prefix as the in-message path
  (3 + 1+1+1+1+1+1 + 10 = 19 against 1+1+1+1+1+1+13 = 19). So the message
  boundary has no gap and no extra edge, even for d = 99 then d = 1.
- End: after the last message's last period, the rising edge happens and the
  `pull` stalls with the line high (100 %) for the rest of the recording.
- Start: the line is low (PIN_CLR in setup, `set pins, 0`). The engine spins
  on `skip txdata` / `jmp idle` until the first word arrives, then makes the
  first rising edge.

## Instruction count

pwm.pasm: **30 instructions** (one program, engine 0; the assembler reports
"30 words").

## How I checked the waveform

`stranger/pwm/check.py` is my own checker, written from TASK.md. It reads a
`run_handin.py --trace` file and the messages, and checks that:

- the line is low at the start and the first edge rises;
- there is one more rise than falls, with the order rise < fall < rise;
- the number of periods (rise to rise) equals the sum of `cycles`, and each
  period is matched to its message in order;
- every period is 1786..2380 clocks long;
- high/period equals duty/100 exactly, as a `Fraction`;
- the line is high at the end, with no edge after the final rise.

`stranger/pwm/mkmsgs.py` writes the test message sets:

- a single message (37 %, 5 periods);
- extreme changes from one message to the next (99→1→99→1→50, with 1 to 3
  periods each);
- 10 random messages;
- 16 messages of 100 periods each, with duties of 1, 2, 50, 98 and 99. This
  is the longest test, 3.2 M clocks, under the 10 M limit;
- 40 messages of 1 period each;
- every duty from 1 to 99;
- 5 more random sets.

All of them gave "OK" with "host rule: OK". The runner showed about
1000 clocks of high after the last rise (the tail).

## Manual: hard, missing or unclear

- programming.md "Assembler" documents `python3 -m pemu.asm --timing`. That
  fails with `ModuleNotFoundError: pemu.timing` in this copy, so I counted
  the ticks by hand. The comments in pwm.pasm give them, and the checker
  confirmed them on the model.
- isa.md 2.5 / 3 "JMP conditions": `jmp x--` jumps if X != 0 *before* the
  decrement. This is clear, but easy to get wrong. I depend on it for the
  "decrement X" idiom (`jmp x--, next`), used only where X is known to be
  nonzero.
- The CRC register is used as a general storage register (`mov crc, x` /
  `mov x, crc`). isa.md 2.3 only implies that it is safe while CRC_IN and
  CRC_OUT are off: a step happens only on `IN/OUT n=1` with those bits set.
- The manual does not say directly how a host should tell that "the last
  message is on the wire". I decided on: TX level 0, STALLED set, and PC0 at
  the `pull` label.

## Decisions made without certainty

- Packing duty and cycles into one 16-bit word counts as "split into bytes
  as you like". It is not host-side protocol work: the 20× scaling and
  everything else stays in firmware.
- 25 kHz exactly (2000 clocks) was chosen over any other period in the
  range, because it makes d/100 exact for every integer d.
- On the RTL, host accesses go over SPI and are slower. The firmware only
  needs the next word by the next message boundary, and a message lasts at
  least 2000 clocks. After the first two messages the FIFO is up to 4
  messages ahead, so SPI latency (a few hundred clocks per access) should
  not starve it. I could not run the RTL here.
