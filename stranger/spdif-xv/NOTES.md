# S/PDIF receiver

**Claimed grade — pass.** Engine 0 runs `spdif.pasm`, **12 instructions**
(12 words, wrap 0 through 11). Engines 1 and 2 are unused. The firmware
only reads ui_in[0] (engine pin 8). It never writes pins or directions.

## Framing and clock recovery

The sender starts low at a block boundary. Z, X and Y each have four
transitions, rising, falling, rising, falling. Their last low runs are
3, 1 and 2 UI respectively. Waiting for these four levels in order leaves
at least 7 clocks to set Y and arm the slot 4 edge wait. The final
partial preamble stalls at the second rise, before any data can be shifted.

I used the specified order to pair subframes. Every complete preamble
starts the same 28-slot loop, including parity. Even parity guarantees
low at the end of slot 31. The next rising edge thus starts a preamble.
This assumes a valid uninterrupted stream starting with Z, as in TASK.md.
There is no midstream acquisition, parity rejection or malformed input
recovery. Samples with V set are returned unchanged.

With CLKDIV zero each tick is one clock. Take the synchronized slot
boundary seen by WAIT as clock 0. The two input flops delay all observations
equally (ISA §1). Each slot starts a new timing reference.

| Clock | Action |
| --- | --- |
| 0 | Any-edge wait completes. Delay 3. |
| 4 | Copy pins to X. Its low bit is the first level. Delay 5. |
| 7–9 | Only a 1 has a transition here. |
| 10 | Test the second level with SKIP. |
| 11 | Invert X if the second level was high. A cancelled MOV takes the same tick. |
| 12 | Shift in X bit 0, the XOR of the levels. |
| 13 | Decrement Y and loop if its old value was nonzero. |
| 14 | Arm the next any-edge wait, or pad the final word after parity. |
| 15–17 | Next slot boundary. After parity, the first preamble level wait runs from clock 15. |

The 15-clock minimum also holds when two 1-UI runs make a slot. Both
boundaries are displaced from the same fixed-rate grid, so their
separation before clock rounding is at least (2 - 0.05) UI. Two consecutive
7-clock halves cannot occur. The level wait after parity can complete on
its first evaluation, unlike the any-edge wait inside the loop.

## Output and host

IN_RIGHT and autopush at 16 put slots 4–19 into word 0, low bit first.
Slots 20–31 followed by four zeros fill word 1, with audio in bits 0–7
and V, U, C, P in bits 8–11. The host joins audio, masks V/U/C, drops
parity and groups successive pairs of subframes.

RX DMA drains the FIFO into packet RAM on the clock after each push.
No other RAM user runs during capture. At most 64 words arrive in the
128-word window. After playback plus 32 clocks of margin, the host reads
the DMA address to get the actual word count, sets RAM_ADDR to zero and
reads those words. This costs 4N + 1 reads and one write for N frames.
No host polling or FIFO service is needed during the signal.

## Manual feedback and decisions

- ISA §2.6, Receive line decoding, explains the biphase-mark comparison.
  I couldn't tell which RX_CLK events and phase to expect through the
  deliberate preamble violations, especially for the first data slot.
  A worked trace across a violation would help. I chose explicit pin
  waits and two samples per slot for a directly countable timing bound.
- The tightest point was rearming WAIT. ISA §3, WAIT sources, specifies
  that the first evaluation of an any-edge wait records a baseline.
  This is why the loop must get there by clock 14. The tip on re-locking
  in Programming could mention this one-clock requirement.
- Programming, Host side, describes register writes. I used
  `sw/pemu/hostapi.py` for the async bench helpers and the runner glue to
  confirm that `info["clocks"]` includes the lead clocks. I used short
  DMA per ISA §3a since the entire burst fits without wrapping.

## Checks

From the repository root, run `python3 stranger/spdif/check.py`. It calls
`sender.py` to write SIGNAL.txt and MSGS.json under stranger/spdif, then
calls the supplied `stranger/kit/run_receive.py` twice per signal, with
normal host timing and with `--slow 220`. The sender emits preamble
levels, followed by biphase-mark audio, V/U/C and computed even parity,
then a final 3-UI high pulse and idle low.

All **28 signals × 2 host speeds** passed exact list comparison and
the host rules, **728 frame comparisons** in the sweep. The runs covered

- 8.13, 8.135, 8.145 and 8.15 clocks/UI, nominal 8.13802083, and both
  exact ±1000 ppm frame-rate limits (about 8.129891 and 8.146167)
- no jitter, independent uniform jitter up to ±0.025 UI, and both
  assignments of opposite maximum offsets to rising and falling edges
- observed run lengths of 7, 8, 9, 15, 16, 17, 24 and 25 clocks
- initial idle of 1000, 1234, 1345 and 1500 clocks and final low of
  1 or 500 clocks
- 10 through 16 frames, zero and full-scale words, individual end bits,
  alternating bits, random audio and varied flags.

The generator rounds absolute edge times. At the fast end, 2.95 UI
can be slightly below 24 clocks. I gave the sheet's explicit 24–25
bound priority and removed the ending edge's jitter if rounding would
give 23. The firmware only follows the edges of these long pulses.

I also ran the default 16-frame mixed signal separately at both host
speeds. Both returned all frames with 65 reads and 1 write (limits 768
and 192). These were model checks. I had no RTL run or hidden signal.
