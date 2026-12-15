# Sony SIRC receiver

I claim **pass** for 12-, 15- and 20-bit frames, including every repeat.
`sirc.pasm` assembles to **26 instructions** on engine 0, wrap 0–25, trap 15.
Only input pin 8 (ui_in[0]) is used. There are no pin writes or side-set.

## Decisions and timing

I assumed a stream of valid frames starting from idle, as in TASK.md.
The first low after idle is therefore the start burst. I wait for it to
end without testing its width. The receiver does not handle noise, malformed
frames or starting halfway through a transmission.

At 50 MHz, CLKDIV 1499 makes a 30 µs tick. The low-level wait with delay
28 puts the sample 29 ticks after the first observed low, or 870 to under
900 µs after the synchronized falling edge. Both edges have the same
two-clock synchronizer delay. A zero is already high by 690 µs and a one
stays low for at least 1080 µs. Thus a single sample distinguishes them.
The next mark after a zero starts about 2T later (at least 1140 µs before
edge jitter). Even on the transition from command to address the next
low wait is ready by 1050 µs after the falling edge. After a one, the
high wait sees the rising edge within one tick and the next low wait is
ready within four more ticks, well inside the shortest 510 µs space.

Only the wait for another address or extension bit can time out. TIMEOUT
49 traps on the 50th failed evaluation, 1470 µs after the first. An
internal space lasts at most 690 µs. After the final rising edge, even
for a 510 µs zero, that first evaluation is within 510 µs (900 + 120
minus 510). The handler then needs 11 ticks to push both words and one
more to wait for a new start. Total time to rearm is under 2.4 ms,
inside the roughly 5.7 ms minimum idle gap.

## Firmware and host

The first loop receives seven bits. IN_RIGHT puts these LSB-first bits
in ISR[15:9]. I save the inverted ISR in OSR, then count up from seven
in X for every remaining bit. The ISR retains the latest 16 samples, so
even the 13 bits after a 20-bit frame's command fit. The handler inverts
the samples and shifts right by 11, 8 or 3 positions for 12, 15 or 20
bits. This removes the old command bits and zero-fills the high end.

The first FIFO word holds the address in its low bits and, for 20 bits,
the extension in bits 12–5. The second holds the command in bits 6–0
and the actual bit count above it. The host reads only complete pairs
and splits them by shifts and masks. A status snapshot between pushes
simply defers collection to the next poll.

A 500,000-clock poll interval is 10 ms. Even the shortest frame needs
about 16 ms plus the preceding idle gap, and the four-word FIFO can
hold two complete frames. Three SPI accesses at about 220 clocks each
take about 13 µs. At 47.25 ms maximum start spacing the host needs
roughly five status reads and two data reads per frame, well inside
the minimum budget of 24 reads per frame plus 64. There are no writes
during receive. The last timeout and next poll fit within the 40 ms
grace period even if recording ends immediately after the last space.

## Manual feedback

- In *Programming Chronium*, “Host side” gives register writes and a
  synchronous Core example. I needed `sw/pemu/hostapi.py` and
  `sw/pemu/bench.py` for the async setup, start, run, status and pop
  calls. An async RX example including FIFO level extraction would help.
- The most delicate part was combining the ISA's §2.1 delay rule,
  §2.2 trap timing and §3 WAIT sources. I chose alternating level waits
  because a zero has already ended at sample time. A rising-edge wait
  begun then would miss that transition. The timeout bypasses the
  successful wait's delay, and the sticky TIMED_OUT bit need not be
  cleared to take subsequent traps.
- For word packing I relied on ISA §2.4 (newest bits retained at
  saturation) and §3 MOV destinations (writing ISR resets its count).
  Autopush stays off, so neither count saturation nor resetting the count
  loses a field. A short example of a multi-bit IN with IN_RIGHT would
  make the order of a packed field easier to see.

## Checks

Both runner comparisons matched the exact ordered list and reported
all rules OK. Counts below cover receive, including status polls.

| Signal | Host | Frames correct | Reads / limit | Writes / limit |
| --- | --- | --- | --- | --- |
| mixed | normal | 5/5 | 31 / 192 | 0 / 48 |
| repeat | --slow 220 | 6/6 | 38 / 224 | 0 / 56 |

Reproduce from the repository root with these commands.

```sh
d=stranger/ir_sirc
python3 -B "$d/sender.py"
python3 -B stranger/kit/run_receive.py ir_sirc "$d/mixed.txt" "$d/mixed.json"
python3 -B stranger/kit/run_receive.py ir_sirc "$d/repeat.txt" "$d/repeat.json" --slow 220
PYTHONPATH=sw python3 -B "$d/check_ticks.py"
```

I generated active-low signals field by field, LSB first, with starts
75T apart and the recording ending at the last space. The two runs
start after 100 and 2100 µs respectively. They include 570, 598.74,
600 and 630 µs units, compensated mark errors from −60 to +60 µs,
all three lengths, zeros, ones, mixed fields, the task example and
three successive copies of it at different rates. A 20-bit all-ones
frame at the fastest rate is immediately followed by another frame
at the prescribed cadence.

The additional tick test ran 4,500 single frames successfully using
the model's Engine.execute. It sweeps 1,500 starting phases per case,
cycling through the three lengths with seeded random payloads. Cases
are 570 and 630 µs with alternating ±60 µs mark errors, and random
units across the range with independent ±12 µs edge jitter and up
to ±36 µs rising-edge bias. It checks both raw pushes and absence of
pin writes. This isolates the firmware. The runner tests exercise
the full model, FIFO and host. I did not run RTL locally.
