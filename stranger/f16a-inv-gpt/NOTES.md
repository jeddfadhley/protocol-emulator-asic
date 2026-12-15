# TESSERA-1 sender

**Claimed grade — pass** for every valid channel and data length.

| File | Engine | Assembled 16-bit instructions | Clocks per tick |
| --- | --- | ---: | ---: |
| bits.pasm | 0 | 35 | 1 |
| line.pasm | 1 | 35 | 5 |

Both programs fit in one page each. Counts are from `len(assemble_file(...))`,
including the branch targets after `.wrap` in line.pasm.

## Host and firmware responsibilities

I treated the list length as message metadata. The host gives engine 0
one raw channel word, one item count and one word per data byte. It writes
the packet RAM address once and starts DMA once. This costs L+4 writes
per message against a limit of L+5. The host polls for DMA completion
before reusing RAM. The 64-clock pause between busy polls just reduces
polling traffic. Engine 1 determines the wire timing.

Engine 0 assembles the header from the low nibbles of the channel and
count. It shifts the header and each data byte MSB first through one-bit
OUT instructions. The left-aligned CRC starts at 0x5A50 with polynomial
0x9A70. Copying CRC to OSR after the final body bit freezes the result for
12 further bit transfers. The live CRC can keep changing because the next
message reseeds it.

Engine 0 holds BIT stable while READY is set. Engine 1 reads BIT and
clears READY. From that clear, the slowest refill takes 10 clocks including
the next byte pull or the transition to the CRC. The earliest next read is
three engine 1 ticks later (15 clocks). Packet RAM is populated before
DMA starts. The host leaves its data port alone until the transfer count
reaches zero. DMA can therefore replace a pulled word well before the
next body byte is needed.

Engine 1 starts each symbol high and follows the prefix tree while high.
The falling edge is at tick 10, 20 or 30. The low lasts 10 or 20 ticks.
After the last CRC bit is acknowledged, engine 0 holds BIT low and sets
DONE. Engine 1 checks DONE only at symbol boundaries. An unfinished
prefix reads exactly one more zero before that check. An exact ending
takes no extra bit. END clears DONE so the next header can be prepared.
The idle loop allows 2,000 clocks between frames, longer if data arrives
late.

I omitted finish(). At send return the last DMA fetch has issued. Even
allowing the four FIFO slots and one in-flight word, there can be at most
two whole messages queued behind a frame in progress. Each message takes
at least two words. At most 133 coded bits at up to 1.5 T per bit plus
10 T for SYNC and END give less than 10,500 clocks per frame. The
100,000-clock tail easily covers this backlog, gaps and final idle.

## Waveform checks

I used the kit runner with its default tail. The separate offline
`check.py` isolates bit 0 starting at the reported setup return, checks
the initial and final low levels, splits frames on END, and requires
exact nominal widths for SYNC, every symbol and END. This also gives
D = N. It maps high/low pairs back to codewords, checks the length and
possible single trailing zero, recomputes the CRC with a 12-bit register
and compares each decoded message in order. It also checks every edge
of the task's channel 3, data [165] example against the printed offsets.

- 257 frames including every channel/length pair, fixed patterns, seeded
  random data, and alternating empty and full frames. All 17,770 judged
  edges matched, including all six symbols and all four padded endings.
  Gaps were 2,000 clocks. Final low was 96,485 clocks. The runner reported
  host rule OK and 2,005,618 clocks overall.
- Two additional 16-message runs across channels 0 through 15, one all
  empty and one all 14 bytes of 0x55, passed in 147,176 and 288,569 clocks
  respectively, including the tail.
- I also ran 16 alternating empty/full messages with model reads and
  writes stretched to 220 clocks each, without bursts. All frame widths
  stayed exact. Gaps were 2,000 or 2,380 clocks. This approximates host
  latency. I did not run RTL or the hidden decoders.

To reproduce the main check from the repository root, use the start and
stop clocks printed by the runner (values from my run below).

```sh
d=stranger/f16a
python3 "$d/check.py" "$d/cases.json" --generate
python3 stranger/kit/run_tx.py f16a "$d/cases.json" --trace "$d/trace.txt"
python3 "$d/check.py" "$d/cases.json" --trace "$d/trace.txt" --start 97 --stop 2005618
```

To run the additional delayed-host check, use
`PYTHONPATH=sw:stranger/kit python3 stranger/f16a/check_delayed.py`.

## Manual feedback and decisions

- ISA 2.3, "CRC unit", specifies feeding on one-bit OUT. I took that
  literally for every destination and assumed a wider OUT feeds no bits.
  This matters for `out null, 8` during alignment. The model's OUT
  implementation and the two CRC examples confirmed it. An explicit
  sentence on multi-bit shifts would help.
- Programming, "Tips", suggests flag handoffs. The hard part was finding
  the earliest safe time to read another bit with different dividers.
  ISA 3, "Event flags" and "WAIT sources", supplied the missing detail
  for my calculation. Readers see pre-clock flags and only waiting for
  one auto-clears the flag. I used a wait for zero on the producer and
  an explicit clear on the consumer. A short timing diagram for a
  repeated handoff would help here.
- ISA 2.1, "Next PC", made me interpret wrap as a fall-through rule at
  one address. I placed four short branch paths beyond the wrap point
  because they all jump back explicitly. The assembler and traces
  confirmed that layout.
