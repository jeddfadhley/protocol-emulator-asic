# FlexRay channel A receiver

**Claimed grade — pass.** `rx.pasm` assembles to **31 instructions** on
engine 0 (addresses 0 through 30). Engines 1 and 2 are unused. The only
wire access is input on pin 8, which maps to ui_in[0].

## What crosses the host interface

Firmware locks to each byte, samples MSB first, skips the check bits,
and uses twice the seven-bit length to count payload bytes. The
left-shifting ISR autopushes at 16 bits. Every frame produces

- one word containing reserved, PPI, NFI, sync, startup and the 11-bit ID
- one word containing three zeros, the seven-bit length and the six-bit cycle
- one word per pair of payload bytes, earlier byte in the high half.

The host drains DMA, splits the packed fields and pairs of bytes, and
stops polling after collecting the requested messages. There is no host
signal processing. I assumed valid frames as specified in TASK.md. This
monitor neither validates CRCs nor tries to recover from malformed frames.

## Timing argument

CLKDIV is zero. Tick 0 is the synchronized falling edge in the BSS.
The same synchronizer latency applies to WAIT and IN. After TSS, FSS and
the first BSS high give two high bit times to arm the first edge wait.

For a transition k bits after tick 0, through k = 9, the continuous
offset from 5k clocks is at most 1 + 0.5 + 9 × 0.0075 = 1.5675 clocks.
Those terms cover asymmetry, the difference between two edge jitters,
and clock deviation. Sampling both edges on the same clock grid puts
their integer separation within 2 clocks of 5k. Thus tick 5k + 2 already
sees the new bit even at its latest start, and the following bit can
start no earlier than 5k + 3. Data samples are at 7, 12, ..., 42. Only
the length and cycle portions are sampled in header bytes 3 through 5.

The next BSS is high by tick 47. Its falling edge is 10 bits from the
previous fall, with no asymmetry term, so its continuous error is at
most 0.575 clock and it is seen on tick 49, 50 or 51. All paths to the
next edge wait arm on tick 48, while the line is high. This bounds drift
per byte even in a 254-byte frame.

From the final payload BSS fall (header byte 5 for empty frames), the
remaining nine bits, three encoded CRC bytes and FES take 41 bit times.
Any DTS starts around tick 205. The wait for high at 241 or 242 is late
enough to be past its possible start and well before even the earliest
next TSS after a static frame (nominally tick 310 with minimum idle).
If DTS is still low the wait simply extends until idle.

## Buffering and host speed

A maximum run produces 14 × 129 = 1,806 words. A finite wide DMA count
of 2,046 lets the host calculate how many words are committed even across
the 1,024-word RAM wrap. The two RAM addresses advance independently.
The host drains each snapshot in a burst if available, otherwise with
individual reads, sleeping 512 clocks only when caught up. The engine
produces at most about one word per 100 clocks, so isolated RAM pre-reads
leave ample time for DMA to free the FIFO.

The slow host depends on draining during playback. In a shortest-gap run
of maximum static frames, about 184,600 clocks separate the first and
last output words. At 223 clocks per access this allows about 827
accesses, with 782 data reads needed to fit the remaining words in RAM.
The full slow test below used 13 count reads over the entire run. The
design assumes the stated SPI speed and frame-count bound. Indefinite
maximum-rate traffic could overrun the ring.

## Model checks

For example, run the following from the repository root.

```sh
d=stranger/flexray
python3 "$d/sender.py" full --tss 3 --seed 6
python3 stranger/kit/run_receive.py flexray "$d/SIGNAL.txt" "$d/MSGS.json"
python3 stranger/kit/run_receive.py flexray "$d/SIGNAL.txt" "$d/MSGS.json" --slow 220
```

Every run returned the exact 14 messages in order, with rules OK and
zero host writes during receive. Read counts include status polls.

| Sender | TSS setting | Seed | Normal reads | Slow 220 reads | Limit |
|---|---:|---:|---:|---:|---:|
| full | 3 | 6 | 2557 | 1819 | 14736 |
| mixed | 3 | 6 | 889 | 622 | 5160 |
| mixed | 15 | 42 | 885 | — | 5160 |
| empty | 15 | 6 | 76 | 51 | 512 |
| random | 9 | 41 | — | 919 | 7544 |
| random | 14 | 12 | 1216 | — | 7008 |

The full case uses all 254-byte static frames, 99.85 ns bits, two-bit
TSS and minimum gaps. Mixed cases combine both bit-time limits (99.85
and 100.15 ns) with both rising-edge shifts (−20 and +20 ns), edge
jitter at ±5 ns, DTS of 1 and 20 bits, and both idle limits. Tests span
effective TSS from 2 to 15 bits, IDs 1, 100, 101 and 2047, cycles 0 and
63, null frames, empty frames, repeated bytes, alternating bits and
random data. Random runs also sample intermediate timings. These are
selected tests. I did not run RTL or the hidden judge.

I also ran the kit's guarded playback with a model burst-read adapter
(80 clocks of overhead and 144 clocks per word) on the full case, and
with 160,000 extra idle clocks after the empty case on the normal model.
Both got 14/14 with no rule violations, using 1,824 and 75 reads
respectively.

## Manual and assumptions

- The subtle part of ISA section 3, “WAIT sources”, was that a falling
  edge wait needs to see high during that very wait. The examples in
  “Tips” in programming.md discuss re-locking but left me to calculate
  the one-clock arming window here. Sections 1 and 2.1 were enough to
  work it out. A short edge-wait timing diagram would help.
- ISA section 3a explains DMA wrap and priority. The “Host side” section
  in programming.md didn't tell me which asynchronous helpers support
  wide DMA or burst reads. I used sw/pemu/hostapi.py for the calls and
  its optional burst convention. I chose a decreasing count to avoid
  ambiguity between full and empty at equal RAM addresses.
- For the sender I used direct MSB-first CRC updates with the stated
  initial values and no final complement, sampled edges at the first
  clock at or after each transition, and treated the DTS ending high
  as one bit before idle. The receiver only relies on the specified
  check-field widths and on high idle after the last low.
