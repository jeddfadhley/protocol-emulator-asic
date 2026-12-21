# SQUISH transmitter

I claim **pass** for all messages of 1–16 bytes. Engine 0 runs
`squish.pasm`, **27 instructions** as counted by the ablation checker.
The other engines are unused.

## Host and FIFO

I treated the list length as part of the message value. The host writes
the byte count followed by pairs of unmodified bytes in big-endian words.
For an odd length the final low byte is zero padding. This costs
`1 + ceil(bytes / 2)` writes. There are no host-supplied symbols, snap
indicators, timing values or inter-message waits. SQUISH has no checksum.

Firmware multiplies the count by eight in ISR and shifts the payload out
of OSR one bit at a time. At each new message an unconditional pull replaces
any leftover padding. A second pull gets the first payload word before the
first flip, so either pull can wait safely. The chip drives DATA low during
setup and keeps driving it throughout, leaving it at the closing level
between messages.

I would have used packet RAM and TX DMA to buffer a whole message ahead
of transmission. With those unavailable I used the four-word TX FIFO,
`bench.send` for space checks, and 16-bit autopull. Each full word buys at
least 16 × 40 = 640 clocks before the next payload word is needed. A status
read and a write at about 220 clocks each fit in that time. A poll that
finds the FIFO full already has multiple words queued. This assumes the
runner's continuous host service. A long host pause that starved an OUT
mid-message would stretch a symbol.

No `finish` is needed. After the last write there can be at most one
active message plus four FIFO words, so at most five messages remain even
counting each queued word as a separate message. A message has at most
1 + 128 + 32 = 161 symbols since reaching a wall takes at least four bits
from 12. Even five times (161 × 80 + 271) clocks leaves over 34,000 clocks
of the 100,000-clock tail for final idle.

## Timing

With CLKDIV zero, loopback and one output bit, `mov pins, ~pins` flips
only DATA. Y holds the length minus four. Count the flip itself at offset
zero. Every path to the next symbol reaches `duration` at offset 14.

- The initial flip and the low wall reach `low_wall` at +4. Its three
  clocks bring them to +7, where the high wall also enters `snap`.
  Setting Y to 8 takes seven clocks with its delay.
- Otherwise the count test is at +8, the updated count is saved at +9
  and OUT is at +10. After the branch at +11 a one takes an add and a
  jump. A zero takes a decrementing jump with one delay tick. Y is at
  least 5 on this path, so the decrement always branches.
- Copying Y to X takes one clock. The loop executes Y + 1 times including
  its final untaken jump. The flip spacing is therefore
  `14 + 1 + 5 × (Y + 1) = 5 × (Y + 4)` clocks.

Testing for both walls before testing the count ensures a final wall
still gets a snap. With zero bits left, the last flip has already closed
the message. The eight 32-clock idle iterations plus control and loading
give a minimum closing-to-opening gap of 271 clocks.

## Checks

From the repository root, run `PYTHONPATH=sw python3 -B stranger/squish-tx/check.py`.
The script runs the supplied ablation checker around `run_tx.py` with
the default tail. It uses the reported setup and end clocks, extracts
bit 0 changes after the initial capture sample, splits at gaps of at
least 250 clocks and decodes each frame according to TASK.md. It checks
the reference, timing, steps, mandatory snaps, final length, bit count
and trailing idle, then compares the decoded bytes in order. It also
requires exactly nominal spacings. I checked the example [240] by hand
as well. Its first flip was at 50 and its last at 710, with both snaps.

| Model inputs | Messages | Exact symbols | Total clocks |
|---|---:|---:|---:|
| Every single-byte value | 256 | 2,400 | 310,487 |
| Seeded bytes at every length 1–16 | 16 | 1,179 | 168,628 |
| 16-byte messages including repeated walls, alternating bits, runs near each wall and seeded bytes | 16 | 2,250 | 234,288 |

All three runs passed the host and ablation checks. The shortest gap in
each was 271 clocks. I also repeated the last set on a model bench padded
to 220 clocks per host access. All 2,250 symbols were exact in 244,320
clocks with the same minimum gap. This approximates SPI throughput.
I did not run RTL or the hidden decoders.

## Manual observations

The difficult part was balancing the snap paths with the two data paths.
ISA sections 2.1, 2.5 and 3 (JMP conditions) resolved the timing of a
cancelled jump and the last countdown tick. Section 2.4 made it possible
to include a refill in the OUT tick.

The “Test bench” table in docs/programming.md lists only `start(mask)`.
I used `start(1, loopback=True)` after checking the optional argument in
sw/pemu/hostapi.py and the readback behavior in ISA section 1. This avoids
keeping a separate register for the wire level. The same table's timing
notes give 204 clocks for RTL accesses while TASK.md says about 220.
I used the larger figure for the FIFO calculation and slow model test.
