# ORDINAL-4 send

I claim **pass** for all tags and data lengths 0 through 15. This is a
model-tested claim. I had no access to the two judging decoders or the RTL.

| Engine | Program | Instruction words |
| --- | --- | ---: |
| 0 | check.pasm | 32 |
| 1 | frame.pasm | 32 |
| 2 | scan.pasm | 32 |
| Total | | 96 |

All programs start at zero and are loaded once. They would not fit together
in one stock 32-word shared block.

## Host boundary

I treated byte counts as length metadata. Write n for the number of host
bytes (tag and data). The host sends len(data) to engine 0. The descriptor
for engine 1 contains len(data) and the byte count n+1 including the space
for the firmware check. The host supplies the same raw bytes twice, in
reverse order for the weighted sum and forward order for transmission.
Each FIFO word holds two bytes, first in the high half, padding the last
word if needed. One flag tells the firmware that the forward FIFO has been
primed. The host never sees the check result. All nibble selection, group
counts, check insertion, SOF, EOF, permutations and edge scheduling are in
assembly.

The write count is 3 + 2 ceil(n/2), at most n+4. The first four forward
words (or the whole message if shorter) are loaded before releasing the
transmitter. Even a status read and a write at 240 clocks each fit well
inside the consumption time for two bytes (four groups). A FIFO stall on
the reverse pass is harmless. Status and flag polling at the end prevents
reuse of the scratch pins until the last group is complete.

## Firmware

* With the multiplier and add unavailable, engine 0 uses nested decrement
  loops. Reading backwards makes the weight equal to the number of bytes
  left. The original zero-based index is saved on pins 12..15 while
  engine 1 presents each byte on 4..11. Flags 0 and 1 handshake each byte.
  Y holds the bitwise complement of (6 + weighted sum). The first unconditional
  decrement in the reduction loop accounts for the seventh unit. Resetting
  the counter from zero to 250 implements reduction modulo 251. Subtracting
  the resulting counter from 250 recovers the check on pins 8..15.
  The largest unreduced sum is 7 + 255 × 136 = 34687, safely within 16 bits.
* Engine 1 uses the underflow of its reverse byte counter to shift a one
  into the low bit of the byte count. The resulting group counter runs
  from 2m+1 down to zero. At 2 the OSR is replaced with the check from
  loopback, so odd-length padding never goes on the wire. Odd counter
  values mean falling edges. Flags 3 and 2 handshake each group.
* In place of a packet RAM lookup table, engine 1 transmits the high part
  L = floor(V/2) as a pulse on pin 4. Engine 2 samples every two clocks
  starting one clock after the shortest pulse ends. It sees L ones and a
  zero. Counting triples gives the first rank a and the remainder b.
  Pin 4 then carries polarity. Engine 2 saves b on pins 5..6, reads it
  after the first edge and clears those pins. Engine 1 supplies c on pin 5
  before the second rank read. The last rank defaults to zero.
* Engine 2 scans a four-bit mask from Q0 upwards, counting only wires still
  eligible. The selected bit clears and X underflows, so no other bit can
  clear in that scan. After four scans the mask is zero. Writing the mask
  or its complement drives exactly one toggle per edge. Loopback uses
  unjudged pins 4..15 as scratch, so other equipment should leave the
  corresponding outputs free. UIO 0..7 are driven throughout capture.

## Checks and decisions

From the repository root I ran the following.

```
python3 stranger/f10b/verify.py
PYTHONPATH=sw python3 stranger/f10b/slow.py
```

The first runs pio_check.py with run_tx.py and its default tail, then
decodes the changes on bits 0..3 starting at setup return. It checks idle
and cutoff, single-bit changes, segmentation at 400 clocks, edge windows
and frame sizes. It ranks each group via itertools.permutations, checks
delimiters and nibble ranges, reconstructs bytes, independently evaluates
the weighted sum and compares the decoded messages in order.

All 45 messages passed in 2,401,146 clocks, including both worked checks, every length,
all 256 byte values, maximum-length constant patterns and residues near
the modular wrap. Within-group intervals were 39..41 clocks and
between-group intervals 94..112. Both mechanical rules passed. The second
test models a slow host by stretching each read and write to 240 clocks.
Six messages passed including maximum-length, all-zero payloads.

I used the explicit timing windows in TASK.md. In particular, “Timing
tolerance” specifies only a 400-sample minimum between messages. The
checksum work can extend the silence beyond the nominal 15..50 us.
Even the shortest reduction and final subtraction together take at least
500 clocks before the next SOF. At the other extreme the two main sums
take about 140,000 clocks combined for a maximum all-255 payload, leaving
ample room for 16 frames under the 16-million-clock cap.

## Manual observations

* In isa.md sections 1 and 3, the distinction between physical pin 15
  and loopback bit 15 mattered. I used bit 15 internally because loopback
  explicitly reads PIN_OUT for 8..15. I enabled the upper UIO pins too
  because released UIO would read as ones.
* The hardest timing detail was relating flag waits to the pulse sample.
  I used the pre-clock flag rule in section 3 and the next-clock loopback
  rule in section 1. A two-engine timing example combining both would help.
* programming.md “Test bench” describes a simultaneous start. The
  start_writes helper in sw/pemu/host.py enables engine 2 separately.
  I used flag synchronization so the initial phase difference is harmless.
  The same manual section gives 204 clocks per SPI access while TASK.md
  estimates about 220. That motivated the extra margin in the slow test.
