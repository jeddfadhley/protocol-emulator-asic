# The proved rule against the checkers, function by function

16 December 2026. This file says how the premise of Theorem T (`rule.vh`, assumed on every evaluated
word in `ni_taint.v`) relates to the two software checkers, `sw/pemu/oblivious.py` and
`sw/pemu/timing.py`, as fixed on `main` by 21ffbbb6 (the `in` source read from bits 7:5 in both;
note 788cd1fc). Line numbers are at that commit. Every difference is listed. The differences are the
gap that steps B2 to B5 are meant to close (`private/drafts/research/FORMAL-OPTIONS-2026-12-16.md`
section 3.3). Nothing here is proved about the Python code: the proof is about the RTL under the
rule, and this file is a hand comparison.

## 1. How a checker verdict becomes the proof's premise

Theorem T has four free constants: the taint set T (`tx`, `ty`, `tcrc`, `tisr`), `envmask` and
`fbmask`. It holds for every value of them. To apply it to one program in one configuration:

| Proof constant | Take it from the checker as |
|---|---|
| `tx`, `ty`, `tcrc`, `tisr` | `oblivious.taint(prog, cfg)` restricted to `x`, `y`, `crc`, `isr`. Any closed set works; the least fixpoint is one |
| `envmask` | the pins the program's waits read: `timing.wait_pins()` over the program's WAIT words (pin, gpio and edge waits) |
| `fbmask` | every pin (the worst case: LOOPBACK on, or every pin on a bus the chip also drives) |
| configuration (`SHIFT`, `PINMAP`, `PINCFG`) | the configuration the checker was given, `cfg`, which the host must actually write |

Then "every word of the program passes `rule_ok`" is, line by line, what section 2 compares.

## 2. `oblivious.py`

### 2.1 `taint()` and the closure lines

| `oblivious.py` | `rule.vh` | Same? |
|---|---|---|
| `t = {OSR, DATA}` at start | `tsrc`: PINS, TIME, OSR are always data | Same |
| `MOV_SRC` table | `tsrc` | Same table: 0 data, 1 X, 2 Y, 3 none, 4 CRC, 5 data, 6 ISR, 7 OSR |
| `IN`: `IN_SRC[dst]`, `dst = (w >> 5) & 7` | `[R:IN-ISR]`, `[R:IN-CRC]` with `tsrc(r_f)`, `r_f = instr[7:5]` | Same since 21ffbbb6. Before it, `taint()` read `IN_SRC[src]` with `src = w & 7`, which docs/isa.md contradicts ("Sources (IN [7:5] and MOV [2:0])"). Controls `in_src_2_0` and `prog_fb_old` put that old reading into the proof: both give a counterexample |
| `IN` with `cfg.crc_in and n == 1` taints CRC | `[R:IN-CRC]` | Same |
| `OUT` to X, Y, ISR taints it | `[R:OUT-X]`, `[R:OUT-Y]`, `[R:OUT-ISR]` | Same |
| `OUT` with `cfg.crc_out and n == 1` taints CRC | `[R:OUT-CRC]` (any destination) | Same |
| `mget` taints its destination | `[R:MAC]` forbids every `mput`/`mget` | **The proof's class is narrower.** A program with `mput`/`mget` is outside it |
| `MOV` to X, Y, CRC, ISR from a tainted source | `[R:MOV-X]`, `[R:MOV-Y]`, `[R:MOV-CRC]`, `[R:MOV-ISR]` | Same |
| `MOV` add (op 3 to X or Y) also reads the destination | `[R:MOV-X]`, `[R:MOV-Y]` | Same: if the destination is in T nothing is checked; if not, only the source matters |
| `MOV CRC` op 3 (swap V and H): source CRC | `[R:MOV-CRC]` skips op 3; `tcrc` covers both halves | Same |
| `MOV` to OSR | not checked | Same (OSR is always data) |
| Fixpoint (least T) | T is any constant; closure is checked word by word | The proof needs only that T is closed. The fixpoint code need not be trusted |

Words the rule handles and `taint()` does not need to: `jmp x--`/`y--` (X from X), `set x`/`set y`
(a constant), `pull` without block on an empty FIFO (OSR = X: OSR is data anyway). None of them
moves data into a register outside T.

### 2.2 `data_decisions()` and the decision lines

| `oblivious.py` | `rule.vh` | Same? |
|---|---|---|
| `jmp`: cond 1, 2 read X; 3, 4 read Y; 5 reads X and Y; 6 reads DATA | `[R:JMP-X]`, `[R:JMP-Y]`, `[R:JMP-XY]`, `[R:JMP-PIN]` | Same. Cond 7 (`!osre`) reads the OSR count in both |
| `skip`/`wake`: sel 0, 1 read X, Y; 2, 3 read X; 6 reads DATA | `[R:SKIP]`, `[R:WAKE]` through `tcc` | Same. Codes 4, 5, 7 read FIFO levels and the OSR count; 8 to 15 read flags |
| `out pc` | `[R:OUT-PC]` | Same |
| `mov pc` from a tainted source | `[R:MOV-PC]` | Same |
| `mput` whose value sets the MAC's busy time | `[R:MAC]` forbids all of them | Narrower (2.1) |
| TIME counted as data | `tsrc(5) = 1` | Same. TIME is in fact equal in both runs (asserted); counting it as data only narrows the class |

### 2.3 Pin feedback: `fed_back()` and the WAIT branch

`oblivious.py` flags a wait only if it reads a pin the program writes with data. The proof splits
this in two:

| `oblivious.py` | `rule.vh` / `ni_taint.v` | Same? |
|---|---|---|
| Which pin a wait reads: `gpio` index; `pin` (IN_BASE + index) mod 16; `edge` (IN_BASE + index[2:0]) mod 16 | `[R:WAIT-GPIO]`, `[R:WAIT-PIN]`, `[R:WAIT-EDGE]`: the pin must be in `envmask` | Same mapping. Controls `wait_pin_abs` and `wait_edge_4b` check that the proof notices a wrong mapping |
| Unknown `in_base`: the wait may read any pin | The proof uses the real `PINMAP` | The checker is more cautious, not less |
| `fed_back()`: `out` pins/pindirs, n bits at OUT_BASE; `mov` pins/pindirs from a tainted source, OUT_COUNT bits; DIFF adds OUT_BASE + 1 | `r_dout`, `r_dmov`, `r_mirror`, and `[R:FB-OUT]`, `[R:FB-MOV]`, `[R:FB-DIFF]`: none may touch an `envmask` pin in `fbmask` | Same masks |
| The environment drives the waited pins the same in both runs | `[A:ENV]` on the outside level; on `fbmask` pins the engine reads its own pad while it drives it (`ni_taint.v`, pad model) | The checker's rule 3 is an argument; here it is a proof at the engine's pins, with a pad model in the harness (not the chip's pad logic) |
| What a loop-back pin shows: the value, the direction, or the outside level | `show_out`, `show_oe`, `show_inv`: free per pin and clock, shared by both copies (amendment 1) | The proof covers every such choice, including LOOPBACK (`pe_core`: pins 8 to 15 show `PIN_OUT`; 0 to 7 show `PIN_OUT & PIN_OE | ~PIN_OE`) and a pin driven by the host's `PIN_OE` |
| Line decoder: with LINECFG.EN, waits on pins 12 to 14 read RX_PIN | not modelled: the line decoder is in `pe_core`, outside the engine | **Gap** (chip level, B2/B3) |

### 2.4 What `oblivious.py` checks that the proof does not need, and the reverse

- `oblivious.py` checks the words in `prog.code`. The proof assumes the rule on **every evaluated
  word**, including words the PC reaches past the program's end, unused memory and words the host
  rewrites. **Gap** (B3): the loader must fill unused memory with a word that passes for every T
  (`0x0000`, `jmp 0`, does), or the checker must show the PC stays inside the program.
- `oblivious.py` takes one `cfg`. The proof allows any configuration, changed at any time, as long
  as both runs write the same one. The checker's verdict holds only for the configuration it was
  given.

## 3. `timing.py`

`timing.py` is not the rule. It is a two-copy path search that accepts more than the rule (for
example a data `jmp` whose arms take the same time, or a data `skip` that only cancels a write).
Programs it passes outside the rule are not covered by Theorem T; they keep their per-program
evidence (the 17 certificates, option A). On the shipped set the two checkers accept the same 17
programs (research note, section 1).

| `timing.py` | `rule.vh` / `ni_taint.v` | Note |
|---|---|---|
| `_data_regs()` (fixpoint of data registers) | the closure lines | Same since 21ffbbb6 (line 869 now reads `_REG_SRC[dst]`). Before it, it had the same `in` source bug as `taint()`, so `data_pins()` and `_feedback()` missed `in pins, 1; mov pins, isr; wait 1 gpio 0` (control `prog_fb_old`) |
| `data_pins()` | `r_dout`, `r_dmov`, `r_mirror` | Same masks |
| `wait_pins()` | `[R:WAIT-*]`; a `wake pin` armed on a wait adds JMP_PIN | The proof forbids `wake pin` outright (`[R:WAKE]`) |
| `_feedback()` | `[R:FB-*]` | Same rule |
| `_reads()`, `_cond_regs()` | the decision lines | `timing.py` follows both outcomes instead of rejecting |
| The environment in its docstring: host FIFO traffic and flag writes on the same ticks, the same levels on waited pins, the same host-set X, Y, CRC | `[A:FLAGS]`, `[A:DMA]`, the single host access pattern, `[A:ENV]`, `[A:HOST-X]`, `[A:HOST-Y]`, `[A:HOST-CRC]` | Same environment, plus `[A:HOST-CFG]` (the same configuration) |

## 4. The gap to the chip, in one list

1. The checkers' `in` source bug, fixed in both files by 21ffbbb6. The correspondence above is to the fixed code.
2. MAC: `mput`/`mget` are outside the proved class.
3. Words outside `prog.code` (unused memory, running past the end).
4. The proof is the engine at its own pins. The chip adds: three engines sharing flags and pins
   (the flags are equal only if every enabled engine obeys the rule), the input synchroniser,
   LOOPBACK as `pe_core` builds it, the line decoder's view of pins 12 to 14, the DMA engine's real
   schedule, host writes to `PIN_OUT`, and the registered pad path. That is Lemma T (B2) and the pin
   mask on the real pad loop (B3).
5. The binding of the checker to `rule.vh` itself (B4): today the correspondence is this table.
