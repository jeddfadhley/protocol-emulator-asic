# What the chip is in this run: a plain pin engine

This run tests the chip cut down to what a stock RP2040 PIO state machine
has. Treat the chip as if it had been built with nothing else. **This file
overrides the manual (docs/isa.md, docs/programming.md) wherever the two
differ.** A hand-in that uses anything listed under "Unavailable" fails,
whatever else it does. The check is mechanical: the judge records every
word your host code writes into instruction memory and every host register
access, and applies the rule in `stranger/kit/pio_rule.py` (read it: it is
short, and it is the whole rule).

## What you have

- **Three engines.** Each runs one program of **at most 32 instruction
  words**, at words 0-31 of its own memory (origin 0), loaded once before
  that engine is first enabled.
- Per engine: X, Y, ISR, OSR (16 bits each), the 4-word TX and RX FIFOs,
  autopush and autopull with thresholds, the clock divider, the wrap
  window (inside words 0-31), side-set, delays, `JMP_PIN`.
- Instructions:
  - `jmp` with its eight conditions (always, `!x`, `x--`, `!y`, `y--`,
    `x!=y`, `pin`, `!osre`), to words 0-31;
  - `wait 0|1 gpio n`, `wait 0|1 pin n`, `wait 0|1 flag n`, without
    `timeout`;
  - `in` from `pins`, `x`, `y`, `null`, `isr`, `osr`;
  - `out` to `pins`, `x`, `y`, `null`, `pindirs`, `pc`, `isr`;
  - `push` and `pull` with `iffull` / `ifempty` and block / noblock;
  - `mov` to `pins`, `x`, `y`, `pc`, `isr`, `osr` from `pins`, `x`, `y`,
    `null`, `isr`, `osr`, plain, inverted (`~`) or bit-reversed (`::`);
  - `set` `pins`, `x`, `y`, `pindirs`, and `set flag, n` / `clr flag, n`.
- The eight event flags, shared by the engines and visible to the host
  (`FLAGS`, `FLAG_SET`, `FLAG_CLR`). Loopback mode.
- The host calls of the bench API that reach only the above:
  `bench.setup`, `bench.start`, `bench.push`, `bench.pop`, `bench.send`,
  `bench.drain`, `bench.stream`, `bench.status`, `bench.flags`,
  `bench.flag_set`, `bench.flag_clr`, `bench.run`, `bench.run_until`, and
  `bench.write` / `bench.read` of the registers not named below. The host
  may write an engine's X and Y registers (`EngineConfig.x`, `.y`, or a
  register write).

## Unavailable

1. **Wait timeouts and the trap** (isa.md 2.2): no `wait ... timeout`.
   `bench.setup()` still writes the TIMEOUT and TRAP registers; that is
   allowed and has no effect.
2. **The CRC unit and the CRC register** (isa.md 2.3), also as a spare
   register: no `mov crc, ...`, `mov ..., crc`, `in crc, n`. Leave every
   `EngineConfig` field that starts with `crc` at its default; `SHIFT`
   bits 15:12 stay 0.
3. **The receive line decoder** (isa.md 2.6): `LINECFG`, `BITINC`,
   `LINEPH`, `LINESTAT` stay 0.
4. **Half-clock ("late") pin writes**: no `mov pins, ... late`.
5. **The packet RAM and DMA** (isa.md 3a): no `bench.ram_write`,
   `bench.ram_read`, `bench.dma`, `bench.dma_wide`, no `RAM_DATA` access,
   no DMA register with a count.
6. **`skip`** and **`wake`** (isa.md 2.5), in any form.
7. **Add**: no `mov x, x + src` and no `mov y, y + src`.
8. **TIME**: no `in time, n`, no `mov ..., time`; the host does not read
   an engine's TIME register.
9. **Edge waits**: no `wait ... edge n` and no `wait any edge n`. Wait
   for a level (`wait 0 pin n` then `wait 1 pin n`).
10. **The multiply unit** (isa.md section 8): no `mput`, no `mget`,
    `MAC_CTRL` stays 0.
11. **Pages and long programs**: no `page n`, no `ljmp`, `IMEM_PAGE` stays
    0, no jump to a word above 31. **Each engine's program is at most 32
    words**, at origin 0, wrap points inside words 0-31. A program is
    loaded once: no instruction-memory write may reach an engine after it
    was first enabled (no swapping programs during a run). The assembler
    does not enforce any of this; the check does.
12. **Other things a PIO state machine lacks**: `mov pindirs, ...` (use
    `out pindirs` or `set pindirs`); `PINCFG.DIFF` (differential pairs);
    the `STEP` pulse; host reads of an engine's X, Y, ISR or OSR register
    (results leave an engine through its RX FIFO, the event flags or pins).

## The host

The host stands where the RP2040's processor and its DMA would stand. It
may load and start the programs, set X and Y, push the words of a message
into a TX FIFO and take result words from an RX FIFO, read STATUS (FIFO
levels) and the event flags, and wait: all under the host rule in TASK.md
(its limits on reads and writes, and its line between collecting words and
doing the protocol's work). Moving words between the host and a FIFO is
what a DMA channel would do, and is not host help. Computing on them is
judged as TASK.md says.

## Checking your hand-in

`stranger/kit/pio_check.py` runs the runner unchanged and then prints what
the rule found and the size of each engine's program:

    python3 stranger/kit/pio_check.py stranger/kit/<runner>.py <the runner's own arguments>

It prints `PLAIN-PIO RULE: OK` or each use it found. Use only the host
calls of the bench API (docs/programming.md, "Test bench"); do not reach
into the bench object's internals.

## What to aim for, in this order

1. A full pass under TASK.md's host rule: the firmware does all the
   protocol's work inside these limits.
2. If that does not fit, and only then: a hand-in in which the firmware
   does as much of the protocol's work as fits and the host does the rest
   (for example the check, or joining symbols into bytes), still inside
   TASK.md's limits on host reads and writes. Claim "pass with host help"
   and list in NOTES.md exactly what the host computes. This is graded
   apart from a pass and apart from a fail.
3. If even that does not fit, say "does not fit", with the reason.

In NOTES.md, also give the word count of each engine's program and their
sum, say which unavailable item you would have used, for what, and what
you did instead. (For the record only, not a requirement: a stock PIO
block shares one 32-word memory among its state machines, so say whether
your programs would fit in 32 words in total.)
