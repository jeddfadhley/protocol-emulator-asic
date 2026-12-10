# Examiner notes: graycode (Round 5)

## Sources
- [GRAY] F. Gray, "Pulse code communication", US 2,632,058 (1953): reflected
  binary code, consecutive words differ in one bit; 2-bit cycle 00,01,11,10.
- [QUAD] Broadcom/Avago HEDS-5500/5540 datasheet: "Definitions" (count = one
  edge of A or B, 4 states per cycle, state width, A leads B for clockwise),
  "Absolute maximum ratings" (count frequency 100 kHz). Quoted from memory, no
  network: I am confident of the definitions and the 100 kHz count frequency,
  less of the exact document number, so TASK.md names the document, not a
  deep link.
There is no single standards body spec for "Gray code / rotary encoder"; these
two documents are the common public references for what the decoder reads.

## Settings
- 2 channels (A = d0 on pin 8, B = d1 on pin 9): the most common Gray-code
  device by far is the incremental quadrature encoder. The decoder packs d0
  as bit 0, so the 2-bit Gray cycle with A on bit 0 gives A leading B for +,
  matching the datasheet's clockwise convention.
- Options fixed: edges = 0 (no per-turn output; not needed), avg_period = 10.
- Nominal rate 50 k counts/s (20 µs/state): a 500-cycle encoder at 1500 rpm,
  a realistic middle of the range, half the 100 kHz maximum.
- Clock 50 MHz: a frame (one move) is at most 255 x 20 µs = 5.1 ms.

## Annotation class: count
The running position. One text per count (the position being left), so it
carries every count and its direction. "phase" carries only position mod 4,
"increment" only ±1; interval/average/rate carry timing, not content.

## Messages
A message is one relative move: nonzero int, -255..+255 (9 payload bits:
510 values). Each draw has ±255 and ±1 (extremes, odd/even lengths, every
end state mod 4), 9-15 random moves of 2-7, 8-64 or 65-254 counts with random
sign, plus one inserted single-count reversal right after another move.
10-16 messages, ~1000 counts total.

## Limits (all in limits())
1. A and B never change on the same clock — [GRAY] one bit per step. (The
   decoder only shows such a change as a half-turn step without flagging it.)
2. Every state >= 10 µs (500 clocks), across rests too — [QUAD] 100 kHz max
   count frequency. Minimum only: no spec gives a maximum state width
   (an encoder may stop or turn slowly); MAX_CLOCKS bounds the total.
3. Recording starts at A=B=0 (rest at position 0; uo_out resets low with
   the reset strap low, docs/isa.md §1) and ends in the state of the final
   position. The end check is a consistency check: the decoded counts already
   cover every count.
MAX_CLOCKS 12,000,000: worst case 16 x 255 x 20 µs = 4.08 M clocks, ~3x
margin for host time between moves. TAIL_CLOCKS 10,000 (200 µs) so the last
state is held well past 10 µs; the decoder needs nothing to close a count.

## Broken waveforms
- binary_not_gray: outputs the binary count on (B,A) — two lines flip together.
- b_leads_a: phase swapped, every move counts the wrong way.
- too_fast: 5 µs states (200 k counts/s), delay loop 4x short — limit 2.
- last_count_missing: off-by-one, the final count of the last move dropped.

## Unsure / decided
- Whether the trace might start with pins high (reset strap): bench default
  strap is 0 (sw/pemu/model.py), so lines start low; TASK.md says so.
- No gap between moves is required by any spec; synth rests 100 µs.
