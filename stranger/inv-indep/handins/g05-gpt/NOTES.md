# Last Standing (g05)

**Claimed grade — pass.** Engine 0 runs `last_standing.pasm`, 31 assembled
instructions. The host packs the unmodified count at index i into bits
3i through 3i+2 of one TX word. Each send uses one write of the six allowed.
All decisions about visits, levels, parity and timing happen on the engine.

## How it works

Y holds 1. Firmware places that single marker bit above the four counts in
OSR. Each visit removes the low three bits. A zero sends 0 and disappears.
A positive count sends 1 and enters ISR decremented by one. ISR starts at
the marker and shifts left by three for each survivor. Copying ISR to OSR
thus puts the last survivor first for the next round. The marker alone
means empty, even if all remaining counts are zero. Both lists fit in 13
bits. The CRC register is scratch space with automatic updates disabled.
Each 1 inverts it, so its low bit is the parity to append.

One engine tick is five chip clocks. Each cell takes 40 ticks, with D set
at tick 0 and C high from tick 10 to tick 30. Both paths through visit take
five ticks. The two conditional moves on a round boundary cost the same
even when skipped. The parity path also allows five ticks before writing D.

Firmware drives D low at the end of parity and spends 400 ticks in the
idle loop alone. With data queued, the next frame starts 413 ticks after
frame end. Only the initial pull of each message can stall. I omitted
`finish` because at most one message is in progress and four more can be
queued. Even five maximum frames with gaps take under 44,000 chip clocks
in the 100,000-clock tail.

## Waveform checks

From the repository root, the following reproduces the mixed test.

```sh
d=stranger/g05
python3 stranger/kit/run_tx.py g05 "$d/messages.json" --trace "$d/trace.txt" |
    python3 "$d/check.py" "$d/messages.json" "$d/trace.txt"
```

The offline checker uses the original counts and explicit ascending and
descending rounds, then sums the bits modulo two for parity. It masks the
trace to C and D, checks idle at setup, infers each frame origin from the
first C rise minus 50 clocks, and compares every transition and its time
to the nominal waveform. It requires at least 2,000 clocks from each
frame end to the next origin or capture end. Exact agreement proves all
pairwise bounds and gaps for one common f = 1. Internal low runs are at
most 100 clocks, so the 1,000-clock grouping threshold separates frames.

The 16 mixed messages matched all 662 edges, including the example, with
one write per message. I also tested 16 consecutive maximum-length
messages. Both cases passed again on the model with host accesses padded
to 220 clocks each. This tests slower host traffic. I did not run RTL.

I ran the supplied runner over all 4,096 messages in eight batches of 512,
one batch per value of count 3, with the other counts in lexicographic
order. All 184,874 judged edges matched exactly. The checker verified
the gaps and the runner reported one host write per message throughout.

## Manual and decisions

- In ISA §2.4, I had to combine the shift directions with the narrow-value
  rule to understand multi-bit order. I chose rightward OUT and leftward
  IN. Each three-bit count retains its bit order while the sequence
  reverses. A worked example of several fields moving between the two
  shift registers would have helped.
- ISA §3, JMP conditions, says X decrements even on fall-through. I reset
  X explicitly to zero on that path and counted the idle loop as 20
  executions starting at 19. ISA §2.5 confirmed the timing of skipped moves.
- The Test bench section of programming.md gives 204 clocks per RTL access
  and TASK.md estimates about 220. I used 220 for the extra model test.
  The transmitter depends only on FIFO availability between frames.
- I interpreted “all other bits zero” as applying to the two-wire sample.
  TASK.md says only pins 0 and 1 are judged. I left unused GPIOs released,
  so their pull-ups appear in the raw runner trace.
