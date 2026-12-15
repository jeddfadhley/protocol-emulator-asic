# Seesaw receive

**Claimed grade — pass** for the specified test of 8 to 16 messages with
sender timing inside the allowed range. I ran the reference model only.

| Program | Engine | Assembled 16-bit words |
| --- | --- | ---: |
| seesaw.pasm | 0 | 126 |
| guard.pasm | 1, EAST | 88 |
| guard.pasm | 2, WEST | 88 |

Counts are from `len(assemble_file(...))`, so each `ljmp` counts twice.
All engines run at CLKDIV 0. They never write pins.

## What happens on the chip

Each guard waits for a rise, checks high on the next 27 clocks, then
waits for a fall at offsets 28 through 60 inclusive. A timeout or early
fall sets a shared reject flag. It also checks low for 27 more clocks after
a fall. The long straight-line sequences are intentional. Each test takes
one sample, and wrap returns to the rise wait without losing a sample.

Engine 0 waits for either wire using WAKE. While a pulse is high it waits
for the active wire to drop or the other to rise. It samples both again
one tick after that wait. For a normal falling edge both must be low.
Its longest path to the falling-edge wait on valid input is 27 ticks
after the rise (an EAST repeat). After the fall it saves complemented TIME
at +3. The next rise wait runs from +27 through +599, trapping on the
600th low sample. At rise +1 the sum with TIME is space length minus 3
modulo 65536. Accepting 25 through 57 implements the inclusive 28–60
window, including across a TIME wrap. On a valid frame the gap handler
can be back in the first falling-edge wait by +24 relative to the earliest
next rise. This is why even a 600-clock gap works.

A new burst appends three zero bits to ISR. A repeat increments the
low digit, rejecting overflow. WEST and SECOND track the burst position
within each group of four. On a WEST-to-EAST change the previous two
digits must be payload. For their six-bit value p, the checksum update
is `(64*c + p) % 61 = (3*c + p) % 61`. Firmware forms the address,
and MAC.RD looks up the reduction in a constant table at RAM 0–243.
RDQ holds the new remainder. At a gap the pending pair is compared
directly to RDQ, so even 61–63 cannot masquerade as smaller checks.
Firmware requires EAST first, a final WEST in the first pair, 1–10
complete values, a matching check and a clear reject flag.

MAC.WR stores tentative 12-bit values starting at RAM 256. MAC.ACC
counts them. The CRC register is just a saved address here. Only success
advances it and pushes the count to RX DMA, which stores lengths from
RAM 512. Rejection reuses the same space for the next frame. There is
room for all 160 values and 16 lengths. The host installs a fixed table
independent of the signal and later collects lengths and slices the
contiguous array of values. With k lengths and v values it needs
1 + k + v reads and two RAM address writes for a nonempty result.

## Checks

From the repository root, for example,

```sh
python3 stranger/f18b/sender.py corners
python3 stranger/kit/run_receive.py f18b stranger/f18b/SIGNAL.txt stranger/f18b/MSGS.json --slow 220
```

The sender independently builds four-character octal strings and reduces
the entire concatenated integer modulo 61. It writes both files next to
itself. I compared exact lists and checked the runner's host-rule report.

- `example` gives the task's [5, 300]. `corners` runs all four combinations
  of 28 and 60 for pulse and space, with 600-clock gaps, one initial
  idle sample, zero values, all ones, repeated values and mixed messages.
- `jitter` uses 0.95, 1.05 and random duration factors with independently
  displaced edges by up to two samples. `windows` independently draws each
  pulse and space from 28–60. Both cover lengths 1 through 10.
  I ran the ordinary model and the runner's slow mode, including
  seed 3380 with randomized SRAM power-up in slow mode.
- `errors` inserts wrong check digits (including 61–63), wrong burst
  counts, eleven values, nine pulses, pulse and space lengths of 1, 27,
  61 and 599, a missing space, a WEST start and simultaneous highs.
  Both modes returned just the six interspersed good messages.
- `sweep` covers every integer duration from 28 to 60 for both pulses
  and spaces. After correcting my sender to preserve the 600-clock gaps,
  all eight messages passed. With `--slow 220`, `short` returned all
  sixteen [0] messages at minimum timings. `max` returned all sixteen
  ten-value messages of 4095, using 177 of 1280 reads and 2 of 320 writes.
- `wrap` includes a 66,000-clock gap. `complete` and `cut` compare 600
  and 599 final low samples. The latter two returned the expected lists
  both normally and with slow accesses. I also called `rxcommon.run`
  directly on the ordinary model with the collection limit set to 16
  for `cut`, `complete`, `errors`, `sweep` and an idle-only capture. This
  checked for extra outputs without relying on the known list length.
  All matched, including an empty list for idle.

## Decisions and limits

I used the explicit receiver windows in TASK.md, even though the nominal
sender plus jitter occupies a narrower range. The worked example starts
at the first rise, so the sender prepends idle as required by Errors.
I took the 1–10 value limit from Message even though Errors item 5 only
states the lower bound and divisibility.

The runner includes the 2,000-clock lead in `info["clocks"]` and holds the
final level indefinitely. There is no pin denoting the end of the capture.
The earliest DMA snapshot accounts for one bench drive clock, two
synchronizer clocks, 17 clocks from gap timeout through DMA, and the
read prefetch. I collect at most the requested k messages. A slow read
can see a final silence extended by playback, so the cut test in slow
mode relies on k being the number of good messages. The firmware alone
cannot tell when playback stops. I assume the specified idle start and
end for judging. I haven't established recovery for arbitrary streams of
glitches. In particular, if an illegally brief last pulse ends before
engine 0 reaches its fall wait, a subsequent minimum gap can look too
short for recovery. The guard still rejects the brief pulse.

## Manual feedback

- In programming.md, “Instructions” shows `set flag, <n>` and
  `clr flag, <n>`, while “Tips” uses `set flag` in prose. I initially
  tried the space-separated form used in flag conditions. The assembler
  requires the comma for set/clear and no comma inside a SKIP condition.
  An example showing both together would have helped.
- ISA 2.2 and 2.5 were important together. I counted the first stalled
  wait as evaluation zero and let a matching pin win on the last
  evaluation. The inclusive boundary tests support that reading.
- The hard part of ISA 3 was keeping local targets on the correct page
  while balancing both paths to the timed wait. A page-alignment
  directive or listing of label addresses in the programming guide
  would help. I used the assembler's Program.labels and lines.
- ISA 3a and 8 explain the shared packet port. I kept host RAM accesses
  out of reception so MAC timing would be predictable. The DMA only
  takes a slot after the check, outside the lookup and value store.
