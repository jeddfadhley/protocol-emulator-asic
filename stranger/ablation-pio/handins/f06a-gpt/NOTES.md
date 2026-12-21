# TALLY receive

I claim **pass** for TASK.md's judging run of valid messages, with no
host decoding. I tested all payload lengths 1 through 15. The limitations
on malformed signals and very long idle periods are below. I have only
run the reference model, including the slow host simulation.

| Engine | File | Words | Work |
|---|---|---:|---|
| 0 | `bytes.pasm` | 32 | Assemble bytes, check padding, hold back the check byte, push payload and separators |
| 1 | `check.pasm` | 32 | Check length and rotate-XOR checksum |
| 2 | `bursts.pasm` | 32 | Receive pulses, distinguish markers and recover symbols |
| Total | | 96 | Exceeds 32 words in a shared memory |

All three start at word 0 with divider 0. The checker reports 32/32/32
and PLAIN-PIO RULE OK. I would have used WAIT timeouts to separate bursts
and TIME plus add to measure intervals. Instead I used delayed pin tests
and a countdown. With no packet RAM or DMA I stream to the four-word FIFO
and use spare pins between engines. With no bitwise XOR instruction I
branch on a bit and conditionally complement the other bit.

## Signal path and decisions

I read “only listens” as applying to the two TALLY wires. Neither is
driven. Setup enables three otherwise unused bidirectional pads as links
between engines, with no external wiring. This assumes uio[0:2] are free
and their driven levels are readable. ISA section 1, “Pins”, distinguishes
the input and output columns but doesn't explicitly describe that board
connection in normal mode. I used the bench's resolved uio levels and
tested them on the model. Global loopback would hide CLK and DAT.

* Engine 2 waits for CLK high and then for the exact fall. A decrement
  leaves Y = 4 - n, including wrap to 65535 on pulse five. Appending DAT
  to ~Y gives 2(n - 5) + d modulo 65536. Thus 0 and 1 identify end and
  start, and the low three bits of the negative values are the symbols.
  DAT sampled two ticks after a fall is still the level at the first
  rise on every legal burst. I used the DAT edge rule even where the
  example's DAT transition times differ from the nominal lead.
* From a fall, CLK must be low at +39. High at +60 means another pulse.
  On data, CLK must also be low at +79, +119 and +159. A start checks
  +159. The next burst is looked for every three clocks from +189 to
  +240 inclusive. Even a rise at +160 with just 40 high clocks is still
  high at +189, with time to reach the fall wait. At end, samples every
  31 clocks from +72 through +599 guard the boundary. The next wait at
  +630 still catches a +600 rise. All offsets use synchronized levels,
  so the input latency cancels. OSR empty means outside a frame at
  burst classification. The active value 17 doubles as a loop count.
* Engine 2 sends MSB first on uio[0], with uio[1] indicating end.
  Flag 1 strobes bits at +68, +108 and +148. Engine 0 can take 74 ticks
  from one flag wait to the next when forwarding a byte. One intervening
  flag stays pending and its data is sampled before the third bit reaches
  the synchronized input. Otherwise a bit takes only five ticks.
* Engine 0 keeps a completed byte until another byte makes it payload
  or an end marker makes it the check. The residual ISR must be zero and
  Y must be at least 5, i.e. only 0..2 bits left. Since input arrives in
  exact triples this also checks the required symbol count. Flag 2
  announces the byte type on uio[2], then flag 3 strobes eight bits on
  the same pin, six clocks apart.
* Engine 1 builds 0x5A from 22 and its low two bits. It duplicates the
  check in ISR, drops the first OSR bit and uses the next eight, giving
  a one-bit left rotation. Both XOR paths take six clocks. The last
  byte is compared directly. A countdown allows 1..15 payload bytes.
  Flag 6 indicates an unfinished stream and flag 7 latches an error.
* The host only collects engine 0's byte words, groups them by the
  firmware's 0xffff separator and discards the capture on firmware
  failure. It waits through the signal plus 300 clocks for final processing.
  I interpreted the Host and Judging sections as requiring a list of
  messages. There is no JSON field for error reports. I return `[]` on
  rejection and do not provide separate diagnostics for each fault.

## Limits

This is a receiver for the specified sender. It does **not** implement
the complete malformed-waveform diagnostic in “Errors”. It does not
independently measure high widths, monitor every DAT edge, verify both
capture endpoints, or reject every glitch. In particular a short pulse
between tests can escape detection, and a sixth pulse in a data burst
can alias a symbol. The checksum can catch resulting corruption but
cannot establish timing validity. All 96 words are occupied. Exact
per-sample monitoring alongside recovery and checking is the part I
couldn't fit.

The host schedules STATUS at 1,500-clock intervals including bus time.
At the fastest legal spacing a symbol takes at least 200 clocks. Four
successive byte intervals span at least ten symbols, so there is room
for polling and the first pop before a fifth word. The end marker and
next start add additional time. A status and four pops at 223 clocks
each fit in one interval. No receive writes are needed. The host reserves
one flag read and budgets for one payload byte per message, crediting
four more reads as each additional payload byte arrives. It stops polling
after the expected number of separators. The spec gives no upper limit
on inter-message silence. Extremely long leading or intermediate idle
can exhaust the polling allowance, in which case receive returns `[]`.
There is no host interrupt wait in the listed API to cover unbounded
silence with finite reads.

## Reproduction and manual feedback

Run from the repository root, for example

```sh
python3 stranger/f06a/sender.py random --seed 45
python3 stranger/kit/pio_check.py stranger/kit/run_receive.py f06a stranger/f06a/signal.txt stranger/f06a/msgs.json --slow 220
```

The generator checks its encoding against the eight example symbols.
It applies one rate scale and independent integer edge jitter in
[-2,2] to the nominal timeline in fast, slow and random modes. It adds
0..3000 nominal clocks to the 1000-clock message gap in those modes.
The window tests go beyond the rate and jitter model to exercise the
decoder's inclusive limits. All rows below returned the exact lists
and passed both rules with zero receive writes.

| Sender arguments | Coverage | Messages | Slow reads / limit |
|---|---|---:|---:|
| `example` | [12, 200] | 1 | 9 / 88 |
| `random --seed 45` | Random scale, jitter and gaps | 15 | 271 / 784 |
| `fast --seed 43` | 0.97 scale with jitter | 15 | 268 / 784 |
| `slow --seed 44` | 1.03 scale with jitter | 15 | 273 / 784 |
| `windows` | Mixed 40/60 highs and lows, 160/240 burst gaps, 600/1000 boundaries, DAT 20 from either edge | 15 | 251 / 784 |
| `min --fill 0` | 15-byte zeros, all minimum windows | 8 | 185 / 672 |
| `max --fill 255` | 15-byte ones, 60/60/240 with 1000 boundaries | 8 | 293 / 672 |

Seed 45 also passed without slow accesses, 271 reads. Each 15-message
case covers every length once. A direct ModelBench idle test returned
`[]` (run_receive rejects an all-zero signal file). I also ran
`example --fault NAME` without slow accesses for each of `check`, `pad`,
`count`, `cut`, `start`, `end`, `short`, `long`, `early`, `late` and
`boundary`. These include 159/241 burst gaps and a 599 message gap.
Each returned `[]`. The generator leaves the original messages in the
JSON for those tests, so a mismatch is expected.

ISA 2.4 explains the OSR count but I couldn't find the explicit restart
count there. I checked Engine.restart in sw/pemu/model.py and relied on
16 (empty) and a cleared ISR. ISA 3, “Event flags”, was important for
scheduling the first tick after a strobe. The “Test bench” table in
programming.md describes start as simultaneous. sw/pemu/host.py shows
engine 2 enabled separately. I therefore use the idle lead and flags
without assuming simultaneous first instructions. The hardest manual
task was combining those flag semantics, the input synchronizer and
the timing of a driven uio readback. A short worked example of two
engines passing a synchronized bit in normal mode would help.
