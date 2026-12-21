# SKEW-PAIR transmit

**Claimed grade — pass.** All message lengths 0–15. The host queues the
length and each byte as separate left-aligned FIFO values. This costs N+1
writes per send, with none in finish. The host never constructs a cell,
calculates a check or schedules a wire edge. Finish polls for an empty TX
FIFO and engine 0 stalled at its next length pull.

| Engine | Program | Words | Job |
| --- | --- | ---: | --- |
| 0 | frame.pasm | 32 | Announce, serialize N and data, append check, fill and idle |
| 1 | pair.pasm | 31 | Collect six bits, drive two timed cells |
| 2 | check.pasm | 29 | Time the announce and compute CRC-8 |
| | Total | 92 | |

All three start at word 0. These separate programs would **not** fit in
one shared 32-word memory. I would have used the unavailable CRC unit to
fold in the bits on OUT. Instead engine 2 uses loopback, branches, shifts
and a two-bit inversion. That engine also supplies a periodic flag so the
four long announce delays fit in engine 0.

## How it works

I chose U = 128 clocks (2.56 microseconds). Engines 0 and 1 share a
four-clock tick. Engine 2 runs every clock. Loopback carries the serial
bit on pin 7, a bit-stream-active signal on pin 2, and the CRC byte on
pins 15 through 8. I used these spare outputs because TASK.md judges only
pins 0 and 1. Setup drives A and B high before enabling their drivers.
Only engine 0 writes them during announce, and only engine 1 during cells.

* With pin 2 low, flag 2 tells engine 2 to initialize the check and issue
  four flag 4 strobes. The first is 510 clocks after the request. Engine 0
  sees it at clock 512 and drives the second announce edge at 516, measured
  from that request. The first edge was at clock 4. Each subsequent strobe
  takes 512 clocks (16 × 31 + 14 + 1 + 1). The fourth starts the handoff
  via flag 0, leaving 2U before the first lead.
* With pin 2 high, flag 2 supplies one bit to the CRC engine. The initial
  remainder is 0xDE, obtained by advancing 0xFF through the four implied
  high zeros of the length byte (CF, AF, 6F, DE). The firmware builds this
  constant as 27 shifted left three places with 6 appended. For each real
  bit, feedback is the input bit XOR the old top bit, tested with X != Y.
  Zero feedback just shifts in zero. For feedback one, the new byte is
  old bits 6–5, inverted bits 4–3, old bits 2–0 and a one. That implements
  the shifted remainder XOR 0x31. Engine 0 snapshots the byte 20 clocks
  after its last update request, allowing the longer 15-clock path to finish.
* Engine 1 requests a bit on flag 1 every eight ticks for six iterations,
  sampling five ticks after each request. This allows for the byte pull
  between bits. The first data pull is over 2,000 clocks after the length
  pull. Subsequent data pulls are at least one pair period (1,536 clocks)
  apart, leaving time for FIFO service over SPI. After the eighth check
  bit, engine 0 holds pin 7 low and drops pin 2. Engine 1 always finishes
  the current pair before testing pin 2. This rounds up to a multiple of
  six bits and emits exactly the required zero padding.
* Discarding the top ten OSR bits leaves six. The OSR count after each
  three-bit cell selects the falling or rising case via `jmp !osre`.
  The first bit picks the lead wire. Y holds L−1. At the lead, X is
  about to be set to 3. Each taken Y branch adds 32 ticks and decrements
  X. The lag lands at tick 32L. The remaining X iterations add 32 ticks
  each, so the branch to select the next cell is always at tick 131.
  The two paths to the next lead each finish at tick 192, including
  fetching the next six bits when needed. Flag 3 ends the last pair.
  Engine 0 then clears any padding request and waits another 16 × 16
  ticks (1,024 clocks) before accepting the next length.

## Verification

I used the supplied model runner and plain-PIO checker. The independent
trace reader in `verify.py` reconstructs the level at setup return, masks
to A/B, orders edges and applies the integer S windows. It also requires
exact offsets at U = 128. It recovers N from the first cells, derives the
even cell count, checks padding, computes a bytewise CRC from decoded
values and compares the decoded list with the input. It checks gaps,
final idle and absence of extra edges. It verifies the CRC test vector
and the worked [167] cell sequence. An early trace showed an eight-clock
shortfall before the second lead of each pair. I added two ticks there
and reran the tests below.

| Suite | 16 messages per run | Cells | Minimum gap in clocks | Total clocks including tail |
| --- | --- | ---: | ---: | ---: |
| mixed | All lengths, including [167] | 394 | 1,344 | 453,185 |
| short | Repeated empty and one-byte messages | 104 | 1,472 | 230,334 |
| long | All length 15, including zeros, ones and alternating bits | 704 | 1,088 | 691,265 |

All three runs covered all eight cell values and had exact edge timing.
Both host and plain-PIO rules reported OK in every run. I also ran mixed
on ModelBench with extra waits before accesses to make each read and write
take 220 clocks. It decoded exactly in 483,140 clocks including the tail.
I had the reference model only. RTL and the two judging decoders remain
untested here.

To reproduce from the repository root, use mixed, short or long for suite.
The last argument is the setup return clock printed by this runner.

```sh
d=stranger/f11b
suite=mixed
python3 "$d/verify.py" generate "$suite" > "$d/messages.json"
python3 stranger/kit/pio_check.py stranger/kit/run_tx.py f11b "$d/messages.json" --trace "$d/changes.txt"
python3 "$d/verify.py" check "$d/messages.json" "$d/changes.txt" 134
```

## Manual observations and decisions

* In programming.md, “Test bench” lists `start(mask)` as starting all
  selected engines on one clock. I found the optional `loopback=True`
  argument in hostapi.py. The actual start sequence in host.py enables
  engine 2 with a later CTRL2 write. I relied on simultaneous ticks only
  for engines 0 and 1. Engine 2 waits on flag 2 and is enabled before
  any message is sent.
* In isa.md §1, pin 15 has no output pad, but loopback explicitly reads
  PIN_OUT for pins 8–15. I used bit 15 internally as the CRC MSB.
  The external trace therefore need not show that bit. I checked the
  transmitted CRC on A/B instead.
* The hardest timing detail was combining the next-clock visibility of
  flags (isa.md §3, “Event flags”) with the tick phase and branch delays
  (§2.1). The first handoff and byte boundaries needed separate accounting.
  For the host, I interpreted “message's values” to include the list
  length and simple MSB alignment to the FIFO, since N is itself the
  length field and OUT takes high bits first (§2.4).
