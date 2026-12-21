# SEESAW receiver

**Claimed grade — pass for the judging workload in TASK.md.** I expect
to receive all tags and payloads from the specified sender without host
help. Error detection on signals outside the timing tolerances is partial.
In particular I measured failures to reject three invalid timing cases
below. I have only run the supplied model, including its slow-host mode.

| Engine | Program | Words | Work |
| --- | --- | ---: | --- |
| 0 | pack.pasm | 32 | Pack the tag, bytes and C, count digits, sequence the two ends |
| 1 | check.pasm | 32 | Check CRC and length alignment, clear the acceptance bit on failure |
| 2 | edges.pasm | 32 | Find toggles, count bursts and detect silence |
| Total | | 96 | Three separate memories |

All three programs start at 0. They would exceed a single shared 32-word
memory. I would have used the CRC unit for the check and TIME, edge waits
and a wait timeout for detecting and timing transitions. Instead the
programs use register shifts, branches, pad readback and a counted poll.

## How it works

The two signal pins 8 and 9 are inputs throughout. I interpreted "only
listens" as applying to the sender's wires. The eight otherwise unused
bidirectional pads are an inter-engine bus and need to be free of other
drivers. Normal pin mode lets the engines see both the bus and the sender.
Flag 0 announces a burst or stop. Flag 1 strobes the CRC engine.

* Engine 2 waits for A high from idle. At each change, compare the new
  pair to the pair **two edges ago**. Equality means two changes on the
  same wire. Inequality means a turn. The inverted older pair lives on
  uio[7:6], with the digit on uio[5:3]. Inverting for read and write
  lets a decrement increment the digit. At a turn, the engine announces
  the old digit and delays overwriting it. The new burst starts at digit
  zero. On silence it reports 7 if the final count is 5 or 6 and both
  wires are low, otherwise 6.
* Engine 0 shifts each digit into the result MSB first. Its X is -2-D.
  A first end digit of 4 or 5 sends it to wait for the next event.
  For legal lengths, ~X = D+1 has ten high zeros, a nonzero four-bit
  value, and low bits 11. The first two tests run here. The last becomes
  a branch in engine 1 via the low two bits of X on uio[2:1].
* During data, uio[0] is high and uio[1] carries each complemented bit.
  Engine 1 dispatches on uio[2:0]. Addresses 5 and 7 process incoming
  1 and 0. X holds the previous CRC high bit. If it differs from the
  incoming bit, the next CRC is formed from bits 6..4, inverted bits
  3..1, bit 0 and a one. This toggles exactly the taps of 0x1D after
  shifting. Otherwise shift in zero. The initial 0x4B is 0xFF advanced
  through four zeros for the upper half of the tag byte. Feeding C as
  well must leave zero. With uio[0] low only dispatch address 0 permits
  that residue check to succeed. A bad length, abort or bad CRC clears
  uio[3], which otherwise retains the low bit of the stop code.
* Engine 0 sends FIFO words with prefix 10 followed by 14 field bits.
  At frame end it sends 10 followed by the remaining 0 to 12 bits and
  one acceptance bit. Thus even an empty final fragment has a word, and
  zero is always an empty FIFO read. The host strips the packing bits,
  concatenates word fragments, keeps records marked accepted, omits C
  and splits out the tag and data. It does no wire decoding, length
  validation or CRC computation. It makes no writes in receive().

## Timing and limitations

With both pin samples taken together the input synchronizer contributes
a common delay. The poll loop samples every ten clocks while unchanged.
Shifting one bit per poll from a cleared OSR gives 16 probes, spanning
150 clocks from the first to the last. The next probe after a turn takes
28 clocks from the detecting sample. The worst polling phase can delay
detection by nine clocks, but the next edge is still observed before a
second edge at minimum spacing. The first edge uses a level wait.
The silence decision falls between the longest valid intra-frame interval
and the shortest valid gap. It works even with no trailing samples because
the runner keeps driving the final levels.

The packer can consume a digit every 26 clocks, or 30 when pushing a
word. CRC strobes within a digit are 15 clocks apart and a CRC step
takes at most 15 clocks. Even at one digit per 30 clocks the packer
produces a full word only every 210 clocks. The four-word FIFO buffers
the short excess over SPI throughput, and the end bursts and inter-frame
gap give it time to drain. Empty reads are spaced by 640 clocks on the
fast model and 590 on slow SPI, with immediate reads after nonempty
results. These intervals target the finite sender gaps in TASK.md. With
arbitrarily long silences or many invalid frames and very few valid ones,
the read budget could run out.

I took Judging to mean messages sent by the specified sender. The
Errors section mentions reporting errors, but the host interface only
returns good messages. I used an acceptance bit and discarded rejected
records. This is not a sample-exact validator for arbitrary bad captures.
A 29-clock interval, a 151-clock interval and a 499-clock gap each went
undetected in separate negative tests (tags 9, 8, 7 with empty data,
changing the first interval of tag 9 or the gap before tag 8). Polling
cannot resolve those boundaries exactly. Startup assumes idle and an
A start. Simultaneous edges, B-first activity, stuck levels, very long
bursts and recovery after arbitrary malformed traffic are not guaranteed.

## Checks

From the repository root, for example,

```sh
python3 stranger/f07b/sender.py lengths jitter
python3 stranger/kit/pio_check.py stranger/kit/run_receive.py f07b stranger/f07b/signal.txt stranger/f07b/messages.json --slow 220
```

The sender checks the two CRC examples and the worked burst sequence.
It finishes immediately after the final edge. Each row below returned
the exact list, passed the host rule and printed PLAIN-PIO RULE OK.
The default seed is 707. Model means no added access delay.

| Sender arguments | Host | Correct | Reads / limit |
| --- | --- | ---: | ---: |
| example nominal | model | 1 | 7 / 84 |
| lengths jitter | model | 16 | 238 / 804 |
| lengths jitter | slow 220 | 16 | 221 / 804 |
| lengths fast | model | 16 | 218 / 804 |
| lengths slow | slow 220 | 16 | 250 / 804 |
| random jitter --seed 602 | slow 220 | 16 | 229 / 824 |
| lengths wide | slow 220 | 16 | 349 / 804 |
| empty min | slow 220 | 16 | 45 / 384 |
| zeros min | slow 220 | 16 | 168 / 1280 |
| ones max | model | 16 | 1163 / 1280 |
| ones max | slow 220 | 16 | 1196 / 1280 |
| sweep min --seed 0 | slow 220 | 16 | 234 / 1280 |
| sweep dense --seed 224 | slow 220 | 16 | 246 / 1280 |
| errors jitter | slow 220 | 11 | 222 / 564 |
| malformed nominal | model | 9 | 215 / 468 |
| malformed min | slow 220 | 9 | 117 / 468 |

The lengths set covers tags 0..15 and payload sizes 0..14 bytes.
Fast and slow scale by 0.97 and 1.03 with nominal gaps 1000 and 2500
respectively and independent jitter up to two clocks. Jitter randomizes
scale and gaps as well. Min and max use 30 and 150 clocks between edges
with gaps of 500 and 2500. Wide varies intervals across 30..150. Dense
uses 30..39 with gaps of 500..530. The two sweeps together transmit
every byte value. Errors corrupts five CRCs. Malformed tests missing,
short and extra end bursts, absent ends, and lengths D = 4, 8 and 66
with a zero CRC residue.

## Manual feedback

* ISA section 1, Pins and Loopback mode, made the global input replacement
  clear. I was less sure whether the test bench would read back a driven
  bidirectional pad in normal mode. I used normal mode because loopback
  would hide A and B, and confirmed pad readback against the runner.
* ISA sections 2.4 and 3, MOV destinations and ops, were key to using
  the OSR count as a timer. It took reading both to see that MOV OSR
  resets the count even for a zero value. A short counted-poll example
  would help. Programming, Assembler, also requires manual tracking of
  numeric addresses for the OUT PC table.
* Programming, Test bench, says pop reads a word. ISA section 4, Host
  interface, supplies the important detail that an empty read returns
  zero and cannot consume a word arriving later in the SPI transaction.
  That made it possible to avoid a status read per word.
