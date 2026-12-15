# RAILFLIP-T2 receiver

**Claimed grade — pass.** The firmware finds and times the edges, decodes
the bits, assembles the fields and checks the capture. The host reads an
error flag and a stream of channel, count and complete 16-bit words.
It does no decoding or CRC calculation on received data.

| Engine | Source | Assembled 16-bit instructions |
| --- | --- | ---: |
| 0 | rail.pasm with ME=0, OTHER=1 (Z) | 16 |
| 1 | rail.pasm with ME=1, OTHER=0 (O) | 16 |
| 2 | frame.pasm | 94 |

Counts include both words of each long jump. Setup prepends the two
assembly constants to the common rail source. All engines run at CLKDIV 0.
No program writes a pin.

## Timing and checks

Each rail engine alternates raw high and low waits. Relative to a transition
seen at tick t it asserts its identity at t+1, EARLY at t+6 and BIT at t+9.
The frame engine sees BIT at t+10. The rail engines check for overlapping
identities, which catches simultaneous and very closely spaced edges even
if they would merge into one flag.

A raw wait alone would miss a short pulse during the flag instructions.
The NRZ decoder watches the same wire, rephasing on every toggle.
With BITINC 1024 and SAMPLE 128 it samples on the 32nd clock including
the transition. Its result is visible to the next wait at t+32.
Any intervening toggle postpones that sample, so WAKE on the stale
level releases the wait at t+32 and reports an illegally early bit.
A transition at t+32 itself releases the raw wait directly.

Every path inside a frame tests EARLY 36 ticks after the last BIT wait
completed. EARLY precedes BIT by three ticks, so this catches intervals
through 39 inclusive. The next BIT wait starts at +38 with TIMEOUT 22.
It accepts through +60 inclusive and traps on a miss. The header controls
exactly how many words to shift in. After the trailer, the analogous
EARLY check is at +496, followed by an unlimited wait. This admits gaps
from 500 upwards even across TIME wrap. I used the receiver windows
in TASK.md, including the 500 threshold despite the longer nominal
sender gaps.

Packet RAM addresses 0..767 hold a fixed CRC transition table loaded
before the capture. X holds 2R + phase. The engine adds 256 for a one
and performs MAC RD. Address bit 8 is the XOR feedback (carry into bit
9 is immaterial), bits 7..1 give the shifted low seven bits, and bit 0
selects the polynomial. Each entry also flips the phase. The engine
compares the result with the received CRC. Z is itself the parity of
the zero count, so the first closing edge must leave Z low. The second
must be on O and leave both rails low.

DMA2 stores fields at 768 upwards. At most 16 × 9 = 144 words fit easily
in the 256 slots. The host leaves RAM alone until reception finishes.
The MAC read has two busy clocks and four intervening instructions
before MGET. No RX push coincides with that lookup. The host uses
two writes and 1 + sum(2 + k) reads on a good capture. Error flag 7
invalidates the entire stream. TASK.md gives no JSON error form, so I
return [] on error and leave the flag set. An idle capture gives []
with the flag clear.

## Capture boundaries and assumptions

I used the kit's definition of info["clocks"], including 2,000 clocks
of lead. The last setup write enables engine 2. On the model the first
tick is clock 0 of receive. A signal sample takes one bench clock, two
synchronizer clocks and ten rail clocks to reach the BIT wait. The
initial guard tests EARLY at clock 2509 for a first legal strobe at
2513. After the final strobe the engine checks END at +486, corresponding
to the last edge's sample index plus 499. END must still be clear.
The host supplies only the capture boundary, using the provided length.

The exact external boundary depends on host bus timing. ModelBench
commits on the last write clock, so the host measures the duration of
a zero-mask flag write during the lead and schedules END accordingly.
This includes the slow runner's padding. SPI commits before the function
returns. I used the minimum 23 SCK periods to the final rising edge
(184 clocks) as the SPI advance to avoid marking a valid tail too early.
On real SPI the initial guard may start slightly early and END may land
late by the unaccounted transaction overhead. Thus invalid captures
just short of the required leading or trailing idle could pass there.
The internal bit and gap windows use only chip clocks. I had no RTL
bench to verify the exact SPI offsets.

## Checks

I generated the toggles independently from the bit recurrence in
TASK.md, including assertions for the entire channel-5 empty frame
and the 0xEB CRC for [1]. I also compared the table to the recurrence
for all 1,024 combinations of register, phase and input bit. To repeat
the full-length fast case and the additional checks from the repository root,

```sh
python3 stranger/f05b/test_signal.py fast full
python3 stranger/kit/run_receive.py f05b stranger/f05b/SIGNAL.txt stranger/f05b/MSGS.json --slow 220
PYTHONPATH=sw:stranger/kit PEMU_MEMINIT=random:505 python3 stranger/f05b/check.py
```

All runner trials returned exact lists with rules OK. Seed 505 unless
specified. Mixed data covers zero, all ones, high bit, alternating
patterns and random words.

| Timing | Data | Host padding | Correct |
| --- | --- | ---: | ---: |
| Nominal | Both worked checks | 0 | 2/2 |
| Constant 40, constant 60, cycling 40..60, each with 500 gaps | Mixed | 0 | 16/16 each |
| 0.97 rate factor, alternating ±2 jitter | Seven words each | 220 | 16/16 |
| 1.03 rate factor, alternating ±2 jitter | Empty payload lists | 220 | 16/16 |
| Random scale, jitter and gaps | Mixed | 220 | 16/16 |
| Random scale, jitter and gaps, seed 260 | Mixed | 0 | 16/16 |

The largest run used 145 of 1280 reads and 2 of 320 writes. I also
tested a model host wrapper with 220 clocks per access including 18
after write commit. All 16 mixed messages at minimum intervals and
gaps passed. This was a timing simulation only.

check.py uses the kit playback and host guard, checking the error flag
as well as the return value. It passed all 64 channel/count pairs, idle,
500-clock capture margins, gaps through 65,575 clocks and the 499/500
tail boundary with slow accesses. It rejected all 71 malformed single
frames including one-clock glitches at offsets 1..39, simultaneous
edges, 39/61 intervals, truncated frames, CRC errors with parity
repaired, bad closing bits and short capture margins. Gaps of 40, 60,
61 and 499 between otherwise complete frames also failed as required.

## Manual feedback

- ISA §2.3 describes a fixed CRCPOLY. I found no instruction to switch
  polynomials per bit or directly XOR a register. The indexed RAM read
  in §8.3 solved this. An example of using MAC RD for a table would help.
- ISA §2.6, Clock recovery and Timing, required combining the rephase,
  threshold crossing and registered output rules. A cycle example for
  NRZ showing an edge just before the sample would have made the glitch
  check easier to design. I counted the transition as increment one and
  verified that decision with pulse injections.
- Programming Chronium, Host side, shows a single engine. For three
  engines I used the BANK, CTRL and CTRL2 details in ISA §4 and the
  actual write order in pemu.host.start_writes. I did not assume that
  start(7) enables all three on the same tick. §4 describes SPI commit
  at the wire level but does not specify bench call latency or the
  offset from commit to return, hence the boundary assumption above.
