# Maple bus monitor

**Claimed grade — pass.** One program, `maple_rx.pasm`, assembles to 29
instructions (engine 0, addresses 0 through 28). It only reads the bus.
The host collects 16-bit words, splits the header bytes and joins each
four data bytes in little-endian order. It does no signal decoding.

## Framing and timing

The firmware counts the four B pulses while A is low. The next falling
edge wait on A must see A high first, so it skips the rest of the start
pattern. An initial fall of B to present a zero has no effect. Thereafter
A and B falls alternate. A level wait for low would risk counting a data
zero as a clock. The directional edge wait sees the line go high before
it accepts the next low.

With CLKDIV zero, both inputs have the same two-clock synchronizer delay.
The instruction after each clock wait samples the other line one clock
into the hold, which lasts at least six clocks. On A falls, MOV snapshots
the pins and OUT discards A before IN takes B. On B falls, IN takes A
directly. The next edge wait starts at most six clocks after the last
fall, including the transition to the checksum. It can see the clock
line high even at the shortest bit time, since the high phase extends
over at least the last 12 clocks. There is no accumulated timing error.

The first four bit pairs give the length in Y. They also stay in the ISR
as the first byte of the header. Another 12 pairs complete the header,
then each iteration consumes 16 pairs per data word. Autopush packs
two whole bytes per FIFO entry, first byte high. The firmware skips four
checksum pairs and waits for B to rise, which spans both end pulses.
I assumed valid normal frames as specified. I did not validate the XOR or
implement recovery from malformed frames.

## Host and buffering

Wide RX DMA runs continuously around the 1,024-word packet RAM. Each
batch reads DMA0_ADDR once and drains up to that snapshot via RAM_DATA.
There are no writes during receive. The firmware produces at most one
halfword per 384 clocks (16 times 24). Starting empty, batches stay below
256 words. Even a 256-word batch plus one pointer access at 223 clocks
each and the next 32,768-clock sleep take 90,079 clocks, enough for fewer
than 236 new halfwords. The final snapshot also fits easily in the grace
period. RAM reads can defer DMA by one clock, well inside the FIFO margin.

## Checks

I generated signals from TASK.md with `generate.py` and used the supplied
`stranger/kit/run_receive.py` on the reference model, both normally and
with `--slow 220`. The slow run approximates SPI. I did not run RTL.

| Case | Coverage | Messages | Reads, normal / slow | Read limit |
| --- | --- | ---: | ---: | ---: |
| smoke | Task example, empty frame, repeated and alternating bits | 3 | 17 / 17 | 240 |
| sweep | All integer nominal periods 24–50 clocks, short and long holds, jitter | 81 | 414 / 411 | 4528 |
| wrap | Three 255-word frames, 24 clocks/bit, 6-clock hold, 100-clock gaps | 3 | 1554 / 1545 | 12400 |
| mixed | Jitter, varying gaps, lengths 0, 1, 127, 128, 2, 254, 255, 0, 3 | 9 | 1590 / 1579 | 12672 |

All eight runs returned the exact list, with zero receive writes and
`rules: OK`. The sweep uses 100 and 10,000 clocks between frames for
the two hold extremes. Short holds round 25% up and long holds round 50%
down to whole clocks. Jitter draws each bit within ±10% of the frame
period, clipped to 24–50 clocks, and varies the hold within those bounds.
The generator rounds odd half periods in alternating directions, allows
half a bit for initial data setup and holds the last checksum bit before
the end pulses. These were test signal choices. The receiver only uses
edge order and the timing margins above.

To reproduce from the repository root, set `case_name` to any table row.

```sh
d=stranger/maple_bus
case_name=sweep
python3 "$d/generate.py" "$case_name"
python3 stranger/kit/run_receive.py maple_bus "$d/$case_name.txt" "$d/$case_name.json"
python3 stranger/kit/run_receive.py maple_bus "$d/$case_name.txt" "$d/$case_name.json" --slow 220
```

## Manual feedback and decisions

- In ISA §3, “WAIT sources”, the important detail was “both during this
  WAIT”. I took that to mean a falling-edge wait entered with the pin
  already low will ignore that low. This matters every time a zero
  becomes the next clock. A worked example of that case would help.
- Programming “Host side” shows register writes but leaves the async
  bench API unclear. I checked `sw/pemu/hostapi.py` for the helper names.
  In particular `dma` on engine 0 selects the 128-word short form.
  I chose `dma_wide` to get the full ring described in ISA §3a.
- TASK.md leaves the 2,000-clock lead ambiguous in the reported length.
  I followed `stranger/kit/rxcommon.py`, which includes the lead in
  `info["clocks"]`, and allowed 16 extra clocks before the last snapshot
  for input synchronization and DMA.
