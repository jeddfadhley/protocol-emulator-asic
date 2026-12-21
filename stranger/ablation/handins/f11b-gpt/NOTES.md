# SKEW-PAIR transmitter

Claimed grade **pass** for all lengths 0 through 15 and all byte values.

| Program | Engine | Assembled words | Clocks per tick |
| --- | --- | ---: | ---: |
| `bits.pasm` | 0 | 56 | 1 |
| `wires.pasm` | 1 | 56 | 4 |

Both programs fit on their own first page. Setup sets the idle levels before
enabling the two drivers. The host writes N and each integer as ordinary
unshifted FIFO words, N+1 writes total. I treated N as a message value since
it is the length of the supplied list. Engine 0 chooses the field widths
and bit order. Engine 1 pushes a completion word after the last edge, so
`send` can wait for it and no `finish` is needed.

## Check and ablation

I would have used the CRC unit (ISA 2.3) to feed the bits from OUT with
polynomial 0x3100. With that unit and register unavailable, engine 0 uses
the low byte of ISR and implements the equivalent serial recurrence.
The four high zero bits of the length byte are implicit. Starting at FF
they give CF, AF, 6F, DE in hex, so the program builds DE before processing
the four transmitted length bits.

For a stream bit b and current byte c, feedback is c[7] XOR b. Duplicating
the low byte with `in isr, 8` puts c[7] in the sign position. Inverting a
copy for b=1 gives the feedback test. Zero feedback just shifts in zero.
For one feedback, the next low byte is `((c XOR 0x18) << 1) | 1`. There
is no general XOR instruction. Complementing bits 4 and 3 amounts to
adding 24, 8, -8 or -24 for bit pairs 00, 01, 10 or 11, respectively.
The program chooses this adjustment with sign tests, adds, then shifts in
one. After the last field it sends the resulting byte unchanged.

Packet RAM and DMA could have buffered the whole input. Instead the host
uses `bench.send` with FIFO space polling. The other disabled features
were unnecessary for this transmitter.

## Timing and decisions

I chose a fixed U of 128 samples (32 wire-engine ticks) throughout, which
gives S = 1536. The announce has three 128-tick intervals. After B rises,
144 ticks plus the 48-tick cell preparation put the first lead at 18U.

* Engine 1 requests a bit by setting flag 1. Engine 0 consumes the request
  and sets flag 0 for a one by clock +4. It reads that flag back for the CRC
  at +7. Engine 1 samples at +20 and clears at +32. Requests are at least
  44 clocks apart. Even the longest feedback path followed by a byte load
  takes only 32 engine-0 ticks from the accepting WAIT to the next WAIT,
  assuming data in the FIFO.
* The first data byte is needed over 2000 clocks after the length arrives.
  Eight requests advance by at least two cell periods (1536 clocks),
  leaving room for FIFO polling and a write at about 220 clocks per access.
  I assumed continuous host service as in the task. An arbitrarily long
  host pause with an empty FIFO during a frame would break this timing.
* Engine 1 groups three bits in 34 ticks and spends 14 ticks selecting the
  pin words and counters. For d = v mod 4, the lead-to-lag loop costs
  32(1+d) ticks. The remaining loop and next preparation cost
  11 + 32(3-d) + 5 + 48 ticks, giving exactly 192 ticks lead to lead.
  The lead word depends on the top bit and whether the cell rises or falls.
* Flag 2 accompanies the final check bit. Further requests are suppressed
  and the cleared data flag supplies zeros up to the end of a rising cell.
  This rounds the stream to a multiple of six bits, including the case of
  no padding. A separate firmware loop holds idle for at least 1024 clocks.

The hardest manual detail was combining ISA 2.1 (ticks), 2.5 (cancelled
instructions still take their delays) and section 3 (event flags read the
previous clock's state). The programming guide's “Tips” mentions flag
synchronisation but lacks a worked example with two clock dividers. I
counted in chip clocks across engines and kept the wire engine free of waits
inside the frame. “Test bench” quotes 204 clocks per SPI access while the
task estimates 220. I used the slower estimate for testing.

## Waveform checks

Run `PYTHONPATH=sw python3 -B stranger/f11b/check.py` from the repository
root. It runs the supplied ablation checker and TX runner with the default
tail. It constructs expected edges from the bytewise CRC in TASK.md, checks
the published CRC vectors, pads to six-bit boundaries, and compares every
A/B transition against the exact U=128 schedule relative to each first
edge. It checks idle, inter-message gaps and exhaustion of the edge list.
The two batches cover every length, the worked example, all-zero, all-one,
alternating, walking-bit and seeded random data. Across them the reference
bit recurrence visits all 512 (state, input bit) combinations.

| 16-message batch | Matching edges | Minimum gap | Runner clocks | Paced model clocks |
| --- | ---: | ---: | ---: | ---: |
| One of each length | 852 | 1232 | 452151 | 483460 |
| All length 15 | 1472 | 1104 | 690231 | 721500 |

Both runner tests reported `host rule: OK` and `ABLATION RULE: OK`.
Repeating with model accesses stretched to 220 clocks gave the same edge
counts, exact within-frame timings and minimum gaps. I had no RTL or
judging decoders here.
