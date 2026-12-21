# SEESAW transmitter

**Claimed grade — pass** for all messages of 1–16 bytes. The host queues
the length and the unchanged bytes, one value per FIFO word. That takes
n + 1 writes out of n + 4 allowed. I treated the list length as a message
value because the FIFO carries no list boundaries. Firmware uses it to count
bytes and initialize the check. The host supplies no symbols, check byte or
timing. `finish` polls for an empty FIFO and a stall at the length pull
(word 0), with zero writes.

| Engine | Program | Words |
| --- | --- | ---: |
| 0 | tx.pasm | 30 |
| 1 | check.pasm | 20 |
| 2 | unused | 0 |
| Total | | 50 |

Each program fits at origin 0 in its engine. They would exceed a single
shared 32-word instruction memory.

## How it works

Setup enables the reset-low drivers on A and B. Engine 0 uses SET for the
two wires. Both engines use MOV on loopback pins 8–15 as a byte bus.
The dedicated outputs 8–14 therefore also change. I chose these pins because
TASK.md judges only 0 and 1, and ISA section 1 gives all eight bus bits
loopback readback, including logical pin 15 without a pad.

Flag 0 announces n. Flag 1 announces each data byte. Engine 1 starts with
c = n in the low ISR byte. It duplicates that byte with `in isr, 8`, copies
the result to OSR, extracts the top bit and shifts it into ISR. The low
byte now holds the rotation. It latches the data byte from the bus, then
reuses the bus to expose ISR bit 7 on JMP_PIN. For each data bit, MSB first,
it inverts X if that pin is high and appends X's low bit to ISR. After eight
iterations ISR holds the XOR in its low byte. After n updates it leaves
the check on the bus. Both bit paths cost six clocks. The result is ready
56 clocks after the last data flag, with at least 390 clocks from that flag
to the transmitter's read.

Engine 0 runs at five clocks per tick. It discards the upper eight bits of
each word, then extracts four two-bit values in order. It sends A and B
twice per byte, followed after the check by one final A. Each pulse takes
eight ticks. Both gaps take 12 + 15 times the symbol value in ticks, i.e.
60, 135, 210 or 285 clocks. The A-to-B base is 10 ticks low plus OUT and
the final decrement test. The B-to-A base is two ticks low, OUT, the final
test, the OSR branch and seven ticks on every remaining path, including
byte reload and the last pulse. Each taken decrement adds 15 ticks.

The idle loop before every frame alone gives 20 × 32 × 5 = 3,200 clocks,
satisfying the stricter 2,500-clock sender minimum and letting the four-word
FIFO fill. The fastest payload consumes one byte per 400 clocks. At 220
clocks per access, after a full FIFO loses one word, allow three accesses
for a poll that just missed it, a successful poll and a push. Each further
word costs at most two accesses until full again. Even for 12 refills this
takes at most 25 × 220 = 5,500 clocks against 15 × 400 = 6,000 clocks
from first to sixteenth pull. A later full FIFO leaves fewer refills and
the same four-word head start.

## Waveform checks

From the repository root run `PYTHONPATH=sw python3 -B stranger/f14b/verify.py`.
It generates messages.json and trace.txt in this folder. The three kit
runs used pio_check.py with run_tx.py and the default 100,000-clock tail.
All reported host rule OK and PLAIN-PIO RULE OK.

The checker uses the reported setup and end clocks, masks the trace to A/B,
merges unchanged levels and measures consecutive runs. It requires idle at
setup, alternating A/B starting and ending on A, exactly 40 clocks high,
exact nominal symbol lengths, and at least 2,500 clocks of ending idle.
It groups 8–68 symbols four per byte, recomputes the check from the decoded
bytes and compares all messages in order. The worked example gave check
0xE8 and 2,290 clocks from first rise to last fall.

| Model test, 16 messages each | Pulses | Total clocks |
| --- | ---: | ---: |
| Kit, lengths 1–16 including the example | 624 | 285,976 |
| Kit, byte values 0–255 in order | 1,104 | 390,057 |
| Kit, 16 zero bytes per message | 1,104 | 262,844 |
| 204 clocks/access, lengths 1–16 | 624 | 302,120 |
| 220 clocks/access, 16 zero bytes each | 1,104 | 280,340 |
| 220 clocks/access, 16 bytes of 0xFF each | 1,104 | 510,640 |

The last three tests pad public model calls to approximate SPI access
costs. I did not run RTL or the hidden decoders.

## Manual feedback and decisions

- Programming, “Test bench” lists `start(mask)` without explaining how to
  enable loopback. I used `loopback=True` from `sw/pemu/hostapi.py`.
  That section gives 204 clocks per RTL access while TASK.md says about
  220. I tested both and budgeted for 220.
- The hard part was testing a check bit while retaining both byte streams.
  I would have used `skip xneg` (ISA 2.5) to test a left-aligned bit in X.
  With skip unavailable I used the loopback and JMP_PIN method above. The
  CRC recurrence in ISA 2.3 differs from the specified byte rotation and XOR.
- ISA 2.4 and section 3 describe the pieces of the shift loop separately.
  I relied on MOV to OSR resetting the output count and `!osre` comparing
  it with the pull threshold even with autopull off. This gives an eight-bit
  loop on engine 1 while engine 0 counts the discarded half-word as well.
