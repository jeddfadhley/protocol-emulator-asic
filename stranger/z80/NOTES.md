# Z80 on PEMU: notes

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py z80`):

    z80: PASS  (12817 clocks, decoder z80)

I also ran 40 other seeds (a scratch script in `.tmp/` that replaces the judge's beacon).
All 40 passed, 60 random instructions each. I could not run the second judge: `sigrok-cli` is not
installed in this sandbox. `--export` works, but `python3 -m pemu.sigrok_cli compare` fails
with `FileNotFoundError: 'sigrok-cli'`.

## What is sent

PEMU acts as the CPU side of a Z80 bus. Pin assignment:

| Signal | Pin |
|---|---|
| /M1, /RD, /WR, /MREQ, /IORQ | 0, 1, 2, 3, 4 (uio) |
| D0-D7 | 7-14 |

The address bus is not driven. The decoder treats it as optional.

`scenario` draws 60 random Z80 instructions from rng. It picks from the main table, CB, ED, DD/FD
and DD/FD CB, with random immediates, displacements and operand bytes. Each instruction becomes the
machine cycles a Z80 makes for it:

1. One M1 fetch per prefix byte and one for the opcode. For DD CB d op, the displacement and the
   opcode are memory reads.
2. The displacement and immediate reads.
3. The operand reads (memory or I/O).
4. The operand writes.

The scenario expects the decoder's `instr` annotations, which are the disassembly text.

## Firmware

`z80_bus.pasm` is **26 instructions**, on engine 0 with CLKDIV = 5. One host word describes one
machine cycle: bits [7:0] are the data byte and [10:8] are the cycle kind. It uses autopull with
PULL_THRESH = 11.

- `out pins, 8` puts the byte on D0-D7.
- `out pc, 3` jumps through a 5-entry table (kinds 2-6) to a handler.
- Each handler makes the strobes with `set pins` and delays, with T-states of about 240 ns:
  - **Fetch:** /M1 first, then /MREQ+/RD, then all release, then a refresh pulse (/MREQ alone).
  - **Memory read:** /MREQ+/RD.
  - **Memory write:** /MREQ first, then /WR.
  - **I/O read:** /IORQ+/RD.
  - **I/O write:** /IORQ+/WR.

When the FIFO is empty, the engine stalls in `out` with every strobe high, which is the bus idle state.

## What the host does besides feeding data

- **Machine cycles:** the host turns each instruction into its list of machine cycles: which kind,
  in what order, and with what byte. That is the content of the message. The firmware creates all
  the signalling: the strobe levels for each kind, their order and their timing.
- **Pin setup:** the host sets PIN_OUT high for the strobes, then enables PIN_OE for pins 0-4 and
  7 two clocks later. This follows the glitch-free enable advice in isa.md section 1.
- **Trailing NOP:** the host appends one NOP fetch after the last instruction and does not expect
  its text. The decoder only emits an instruction at the end of the *next* machine cycle; see
  `on_cycle_end` and `state_*` in pd.py. So the last real instruction needs a cycle after it, and
  the trailing NOP's own text can never appear.

## Decisions and doubts

- **Pin placement.** Pins 8-14 reset to 0, unless the reset strap is used, and I saw no way to
  hold `ui_in[7]` high in the bench. If the active-low strobes were on pins 8-14, the trace would
  start with every strobe asserted. The decoder would read that as a fetch cycle, which is a
  spurious instruction. Released uio pins read high (the pull-up), so I put the strobes on uio 0-4
  and the data on 7-14.
- **EX (SP),HL / EX (SP),IX / EX (SP),IY are excluded.** Their table entries are ro=2, wo=2, and
  the decoder's state machine then never returns to idle: WOP1 goes to ROP2, and ROP2 goes back to
  WOP1. Whatever bus-cycle order is sent, the decoder swallows the next instruction's fetch. That is
  a decoder limitation, not a chip one. Every other opcode in the decoder's tables can be generated.
- **One iteration for repeat instructions.** LDIR and the other block repeats are sent as one
  iteration each. A real Z80 refetches ED xx for every iteration, so several iterations would just be
  several instructions.
- **Taken conditionals.** Conditional CALL and RET always get their taken-path bus cycles. A
  not-taken one would also decode correctly.
- **My own copy of the tables.** The disassembly tables in attempt.py are my own rule-based
  version, because attempt.py may not read `decoder/`. I checked them against
  `decoder/z80/tables.py` with a scratch script (`.tmp/check.py`): 0 mismatches on every opcode of
  all five tables.

## Manual: hard, missing or unclear

- **isa.md section 3, "OUT destinations" / `OUT PC`:** "take the low 6 bits of their value".
  - It does not say directly that the target is relative to ORIGIN, like a JMP. I assumed it is and
    used ORIGIN = 0, so it did not matter here.
  - It also does not say whether the remaining OSR bits stay for the next `out`. I assumed they do.
- **isa.md section 1 (reset strap):** the default level of pins 8-14 at reset matters for
  active-low buses. The manual explains the strap, but the bench API (`ModelBench`) has no obvious
  way to apply it. That is why I placed the pins as I did.
- **programming.md "Instructions" table:** it does not list `out pc` with a usage example. The
  jump-table idiom (`out pc, n` into a table of `jmp`s) works, but I had to work it out from isa.md.
- **No sigrok-cli here:** the second judge cannot be run inside this sandbox.
