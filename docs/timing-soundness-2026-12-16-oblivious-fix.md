# The `in` source bug in both taint checks (16 Dec 2026)

Dated note. It records one hole, its fix and its effect on the published counts.
Later changes go in a new dated file. This one is not edited.

## What was wrong

An `in` instruction keeps its source in bits 7:5 and its bit count in bits 4:0
([isa.md](isa.md), "Sources (IN [7:5] and MOV [2:0])"; the assembler,
`sw/pemu/asm.py`, emits `(src << 5) | count`).
Two taint fixpoints read the source from bits 2:0 instead, the field `mov` uses:

| File | Function | Used for |
|---|---|---|
| [`sw/pemu/oblivious.py`](../sw/pemu/oblivious.py) | `taint()` | the independent syntactic check |
| [`sw/pemu/timing.py`](../sw/pemu/timing.py) | `_data_regs()` | the timing tool's pin-feedback rule (`data_pins`) |

So `in pins, 1` was read as `in x, 1`, and ISR was left clean.
`in pins, 8` was right by accident, since 8 & 7 = 0 = pins.

The timing tool's main search was not affected. It marks ISR as data after every `in`.
Only its pin-feedback rule used the faulty fixpoint.

## How it was found

A research review of the formal options found it on 16 Dec 2026, while reading `oblivious.py` against the Verilog rule.
The review's example was the first program below.

## Two programs that show it

Both were run on the Python model (`sw/pemu/model.py`), with IN_BASE 8 and OUT_BASE 0.
Input pin 8 holds one data bit, 0 in one run and 1 in the other.

| Program | Model: pin edges, bit 0 / bit 1 | `oblivious.py` before / after | Timing tool before / after |
|---|---|---|---|
| `in pins, 1` / `mov x, isr` / `jmp !x, short` / `set pins, 1 [7]` / `short: set pins, 0` | none / ticks 3, 11, 15, ... | pass / reject | flagged / flagged |
| `in pins, 1` / `mov pins, isr` / `wait 1 gpio 0` / `set pins, 1` / `set pins, 0`, outputs read back | none / ticks 1, 4, 6, ... | pass / reject | **pass** / flagged |

The second row is a hole in the timing tool too: a wrong "fixed ticks" verdict.
Both rows are tests now (`test_in_pins_one_bit_is_data` in `sw/tests/test_timing_sound.py`).

## The fix

Commit [`21ffbbb6`](https://github.com/jeddfadhley/protocol-emulator-asic/commit/21ffbbb6) reads the `in` source from bits 7:5 in both functions.
It adds three tests in section 10 of `sw/tests/test_timing_sound.py`:

- `test_in_pins_one_bit_is_data`: the two programs above, run on the model and rejected by both checks.
- `test_in_source_taint_every_encoding`: all 8 sources × 16 bit counts. ISR is data exactly when the source is.
- `test_in_source_feeds_pin_feedback`: the pin-feedback rule for 5 sources × 5 counts.

All 11 test cases fail before the fix and pass after it.

## Impact on published results

None. Every verdict on the shipped programs is unchanged.

| What | Before the fix | After the fix |
|---|---|---|
| Shipped program configurations | 73 | 73 |
| Configurations that write pins | 48 | 48 |
| Not flagged by the timing tool | 17 | 17 |
| Of those 17, passed by `oblivious.py` | 17 | 17 |
| Timing tool flags, line by line, on all 73 | as listed | identical |

Two configurations outside the 17 gained extra reasons in `oblivious.py`'s list.
`can_rx` (PULL_THRESH 4, PUSH_THRESH 14, CRC_IN) was flagged and rejected already.
`sbus_rx` (CRC_IN) writes no output pin, so it is not counted.

Three other results do not depend on the faulty function:

- The per-program proofs ([ni-all-results.md](ni-all-results.md), [ni-all2-results.md](ni-all2-results.md)) prove all 17 on the RTL, without either Python check.
- The bounded exhaustive check of 11 December judged only the tool's passes against the model. The fix can only add flags, so fewer passes remain and none was moved.
- [timing-table.md](timing-table.md) is unchanged when regenerated.

## Limits

The fix closes this one hole. Earlier review rounds each found new holes too ([timing-soundness.md](timing-soundness.md)).
The two Python checks are still tested, not proved.

## Files

[`verdicts.py`](timing-soundness-2026-12-16-oblivious-fix/verdicts.py) lists every shipped configuration's verdicts.
[`before.json`](timing-soundness-2026-12-16-oblivious-fix/before.json) is its output on main `148c3758`; [`after.json`](timing-soundness-2026-12-16-oblivious-fix/after.json) on `21ffbbb6`.
