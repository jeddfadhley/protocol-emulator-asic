# g09 · Even Halves

**Claimed grade — pass** for all 65,536 words. Engine 0 runs
`even.pasm`, **99 assembled instructions** (words 0–98, origin 0).
No other engine is used. Each `send` queues the original integer with
`bench.send`, using one of the six allowed writes. All encoding and
timing are in firmware. The separate `check.py` is only for offline tests.

## How the firmware works

The first pass counts ones into Y starting at −8. In the second pass,
while Y is nonzero, the engine appends the complemented bit to ISR and
updates Y by +1 for a new one or −1 for a new zero. Y tracks the weight
of the whole candidate minus eight, including the untouched suffix.
Once Y reaches zero the engine copies all remaining bits unchanged.
This chooses the first valid prefix, including a possible length of zero.

For the exchange, the engine counts the high byte's ones starting at −4.
OSR supplies H bits. ISR starts with L above H, so its top bit supplies
the corresponding L bit each time a new bit is appended. While Y is
nonzero the engine appends the L bit and adds L_bit − H_bit to Y.
At zero it keeps the remaining H bits. The test is at the beginning
of each iteration, so a temporary zero halfway through the update cannot
end the search. The total weight stays eight, so balancing H balances L.

The engine saves H + L before the exchange. Every swap preserves that
sum because the two positions have equal place value. Once the engine
has H′, it recovers L′ as H + L − H′. This saves a second bit stream.
All arithmetic is modulo 65536 and the recovered byte fits in eight bits.

With CRC processing off, the two CRC halves hold scratch values. The
visible half starts at ~0 and decrements on each flip, giving ~a.
The firmware converts that to ~(8a), then decrements it on each exchange
to get ~(8a + b). It inverts this value and emits each of its seven bits
followed by its complement into ISR. The serializer reads the 14 header
bits from OSR and reloads OSR with the body when the header runs out.

## Timing at 50 MHz

CLKDIV is zero. Each tick is 20 ns. The budget from a successful PULL
through the instruction before the first DATA write is fixed.

| Work | Clocks |
| --- | ---: |
| Pull, count 16 bits, initialize flip loop | 54 |
| Flip or copy, 16 × 14 | 224 |
| Split, save sum, count 8 bits, initialize exchange loop | 42 |
| Exchange or copy, 8 × 16 | 128 |
| Recover body, build pairs, initialize serializer | 53 |
| Total | 501 |

The copy paths include delay ticks to match the work paths. A skipped
instruction still consumes its ticks. In each 200-clock cell the firmware
writes DATA at 0, raises CLK at 50 and lowers CLK at 150. It clears DATA
at 6000. That instruction and the hold loop take 1499 clocks. The next
501 clocks complete the 2000-clock gap, so frame starts are 8000 clocks
apart. With no next word the blocking PULL extends idle indefinitely.

The four-entry FIFO decouples signalling from host access times.
The runner calls sends in succession and a status read plus a write
takes far less than a frame even over SPI. No finish hook is needed.
At the last send's return, at most one frame is in progress and four
words are queued. Even five full periods take only 40,000 clocks of
the 100,000-clock tail.

## Waveform checks

I built expected frames by enumerating candidate strings from each
stage's unchanged input, checking both byte weights, and forming the
seven pairs. I masked the trace to bits 0 and 1, checked initial idle,
located the first frame 50 samples before the first CLK rise and compared
every change of level and its sample index, including frame boundaries.
The check requires exact nominal times and at least the full final gap.
It accepts no timing error even where TASK.md would permit some.

From the repository root, the reproducible 16-message test is

```sh
python3 -B stranger/kit/run_tx.py g09 stranger/g09/messages.json --trace stranger/g09/test.txt
python3 -B stranger/g09/check.py --trace stranger/g09/test.txt --start 117 --end 188126
PYTHONPATH=sw python3 -B stranger/g09/check.py --slow 204
PYTHONPATH=sw python3 -B stranger/g09/check.py --slow 220
PYTHONPATH=sw python3 -B stranger/g09/check.py --sweep
```

- The runner reported host rule OK, setup end 117 and 188,126 clocks
  total. All 1,252 judged transitions matched. Frame one started at 623.
  There were 61,503 samples from the final DATA fall. The set includes
  the published example, both extremes, repeated input, a = 15 and b = 7
  in separate frames.
- Separate runner tests covered an empty stream, 4660 alone and a stream
  with one word for each of the 112 distinct headers found by enumerating
  all inputs. The last of these matched all 8,618 edges. For 4660 the
  DATA transition times also matched the example's list in microseconds.
- The slow tests stretched each ModelBench access to 204 or 220 clocks.
  Both matched all 1,252 edges and kept both output enables asserted.
  I had no RTL bench in the permitted files.
- The sweep uses `pemu.model.Engine.execute` on the assembled code, feeding
  one word at each wrap and counting delay ticks in bulk. It checks every
  pin write (including repeated levels), its mask and time, and the 8000
  ticks to wrap. All 65,536 words passed, covering 112 distinct headers.
  This isolates the firmware from host and pad modelling.

## Manual feedback and decisions

- The hardest part was keeping both bit streams and counters in registers.
  ISA §§2.3–2.4 explain CRC scratch storage and shift counts separately.
  A short example using both CRC halves as scratch with CRC32 off would
  help. I used the unconditional swap described in §3, “MOV destinations
  and ops”, and relied on ISR retaining the newest 16 bits after its count
  saturates. The tests exercised both behaviours.
- In Programming Chronium, “Test bench”, the idle example reconstructs
  only six PC bits from STATUS. That can alias words on different pages.
  ISA §4 lists PC0 at 0x76 for the full nine bits. I used FIFO space
  polling only, so no completion decision depends on the truncated PC.
- “Test bench” gives 204 clocks per RTL access and TASK.md says about
  220. I treated these as estimates for queue sizing and tested both.
  I allowed arbitrary leading idle and used the specified trailing
  capture since TASK.md explicitly permits both. No unresolved protocol
  ambiguity affected the implementation.
