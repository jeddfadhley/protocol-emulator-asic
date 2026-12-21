# Common Read receiver

**Claimed grade — pass** for the specified judging task of receiving 8–16
valid messages across the timing range. The host gates the capture, polls
for completion, collects a count and one packed word per frame, and extracts
the three fields. All signal processing and protocol checks run on the chip.
I tested on the reference model. I did not run RTL.

| Engine | Source | Assembled instructions, including both words of each ljmp |
| --- | --- | ---: |
| 0 | clock_a.pasm | 412 |
| 1 | clock_b.pasm | 251 |
| 2 | data.pasm | 208 |

## Design

All three engines run at CLKDIV 0 and restart together. They alternate
high and low level waits. Each timestamps the transition with TIME on
the very next tick. The common input delay and timestamp offset cancel.
A and B sample D a few clocks into the high level, assemble their rows
MSB first and check even parity with CRCPOLY 0x8000. Only one-bit INs
feed that CRC. The 16-bit timestamps don't affect it.

This works for the full rate range. Consecutive edges on A are at least
289 clocks apart and on B at least 485. The nearest possible change of
D after a noninitial read is nominally 130 clocks away, at least 123
whole clocks after scaling and jitter. The two reads of s have no D
setting between them. The initial reads have still more margin. The waits
and samples take fewer than 30 clocks to rearm on either row.

A counts ten pulses per frame, B six. B also watches for the last A fall
and the next A rise, while listening for an unexpected B rise. It flags
a gap longer than about 3,000 clocks as unconstraining. A can therefore
wait continuously without losing an edge during timeout recovery. All
short differences use modular subtraction. Arbitrarily long leading and
interframe idle can span multiple TIME wraps.

RX DMA stores A at 208, B at 560 and D at 768 in packet RAM. A uses 22
words per frame, B uses 13 and D has room for 14 transitions per frame.
After END the engines pass MAC ownership using GIVE and signal each other
with flags.

1. B checks matching row counts and the two copies of s. It writes the
   frame count at 175 and the words at 176–191, each with a in bits 10–4,
   b in 3–1 and s in 0. It also interleaves the two rows in setting order
   and makes a D transition mask per frame at 192–207.
2. A walks the nominal schedule it built at startup in words 32–78. For
   each frame it merges the measured edges in expected order, omitting
   same-level D settings, into a scratch list beginning at 80. It checks
   that the D stream is consumed exactly.
3. D checks every pair in this list. With d in units of ten nominal ticks
   and h in measured ticks, the bounds on 10*f are (h-5)/d and (h+5)/d.
   The gap adds an upper bound (gap+5)/230. RAM words 0–3 carry the
   running interval across frames, initialized to [49/5, 51/5]. Signed
   MAC cross products compare fractions exactly, including equality.
   The maximum valid separation is under 6,000 clocks, so the products
   and differences fit signed 32 bits. Any empty intersection fails the
   whole capture.

I used the fixed rows and their timing constraints to frame messages.
On a valid signal internal low runs are shorter than 1,000 clocks and
accepted gaps require at least 2,249 clocks from the last A fall. There
is no search for another start after an error. Flag 2 reports failure,
flag 7 reports completion. The Host API only returns a list, so a failure
returns [] and leaves the error flag set for inspection.

## Checks

Run from the repository root, with PYTHONDONTWRITEBYTECODE=1 to keep the
read-only directories clean. Change the generator mode for each run.

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 stranger/g06/signals.py slow
python3 stranger/kit/run_receive.py g06 stranger/g06/signal.txt stranger/g06/msgs.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/g06/check_faults.py
```

The generator uses one rate per capture. At the endpoints it alternates
the furthest allowed integer timestamps around a common half-tick phase.
The fast signal starts at sample zero. The random case uses independent
jitter up to two clocks followed by rounding, varied gaps and a long idle.

| Mode | Rate multiplier | Host | Correct | Reads | Writes |
| --- | ---: | --- | ---: | ---: | ---: |
| fast | 0.98 | normal | 16/16 | 88 | 5 |
| slow | 1.02 | --slow 220 | 16/16 | 87 | 5 |
| random | 1.00731 | --slow 220 | 16/16 | 87 | 5 |
| gaps | 1 | --slow 220 | 16/16 | 87 | 5 |
| dense | 1 | --slow 220 | 16/16 | 107 | 5 |

All five reported rules OK. The 16-message budgets are 448 reads and
112 writes. The gaps case probes the timeout boundary and a 65,537-clock
gap. Dense repeats a payload with 44 total edges, selected by enumerating
all 2,048 messages in the sender. Its complete slow run took 1,431,168
clocks including setup and signal. The example, constant D and idle also
worked. The kit CLI cannot load an all-zero trace, so check_faults.py
supplies the three-wire mask to the kit directly.

The fault tests checked the error flag and empty return for wrong initial
D, an extra B pulse in a gap, extra D edges, a change between the shared
reads, both parity faults, cutoff, missing reset, insufficient gap, late
D, simultaneous edges and two frames requiring different rates. A capture
forcing exactly f = 1 passed and shortening its final gap by one clock
failed. These tests exercise error handling without assuming the host
can return a separate problems object.

## Manual feedback and assumptions

- **Programming Chronium, Test bench** and **ISA 2.1, Enable, restart and
  step**. The example uses one engine. For equal TIME values I needed
  the distinction between enabling engine 2 and restarting it. I used
  CTRL2 first with engine 2 headed into a flag wait, then one CTRL write
  to restart all three. The comment in pemu.host.start_writes clarified
  that bench.start(7) enables engine 2 on a later write.
- **ISA 3a, Packet RAM and DMA**. The short form wraps at 128. The wide
  form was essential. A worked example of concurrent RX DMA followed
  by MAC reads would help. I kept the host out of RAM until completion.
- **ISA 4, Host interface** and **Programming Chronium, Test bench**.
  The SPI frame length is documented, but I couldn't derive the precise
  number of clocks from the register change to the bench coroutine's
  return. The kit includes the lead in info["clocks"], holds sample zero
  before playback and stages each new sample for one clock. I followed
  that behavior and added the two synchronizer clocks from ISA 1.
  On the model, including --slow 220, the flag write commits on its
  final clock. For equal-duration SPI reads and writes I assumed 0–16
  trailing clocks. I tested simulated 204-clock accesses with 0, 8 and
  16 trailing clocks. This allowance can relax the final gap test by up
  to 16 clocks and allows that uncertainty in the implicit first rise
  only if A was already high at startup. Physical SPI timing is unverified.
- **Error coverage**. I interpreted the judging promise as valid inputs.
  This is not an exhaustive malformed-waveform validator. An extra short
  pulse entirely between wait evaluations while an engine processes an
  edge can escape detection. Timestamps alone cannot distinguish every
  malformed sequence displaced by a whole timer wrap. Only the three
  protocol wires are observable as signal data.
