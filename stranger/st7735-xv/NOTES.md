# ST7735 receive

**Claimed grade — partial.** All frame sizes and all specified SCL timings
are supported by the firmware. The normal model passed even twelve back-to-back
257-byte frames at 12.5 MHz. With a separate 220-clock delay on every host
access I recovered frames 1–3 and 5–12. Frame 4 was overwritten in part. I cannot guarantee the entire
timing and size range at that host speed. There is no host bit decoding.

## Programs and timing

| File | Engines | Assembled instructions per engine |
|---|---|---:|
| `data.pasm` | 0 | 3 |
| `frames.pasm` | 1 and 2 | 58 |

All engines run at CLKDIV 0. Nothing writes pins or pin directions. I used
the input numbering from ISA §1, so CSX, SCL, SDA and D/CX are GPIO 8–11.
The synchronizer delays all four inputs equally.

* Engine 0 shifts SDA left into the ISR, MSB first, and autopushes every
  16 bits. I used the NRZ decoder as a one-clock delay on SDA. Each change
  on SDA resets phase to zero and the same clock crosses the sample target
  of 256 with BITINC 32768. Between changes RX_BIT holds the correct value.
  Thus if the wait sees SCL rise at r, IN at r+1 reads SDA from r, even if
  SDA changes at a falling edge at r+1. The low wait starts at r+2.
* Engines 1 and 2 independently count parameter bytes for frames 1–6 and
  7–12. Engine 2 skips six CSX-low intervals. After seeing the sixth
  deselection at s it reaches its initial low wait at s+2, in time for the
  earliest next rise at s+3. Each group begins with a guaranteed command.
  For later bytes the jump on D/CX at D0 rise plus one clock still sees
  the D0 value. D/CX cannot change before the fall plus one clock. This
  gives unambiguous boundaries under the one-command-per-frame rule.
  A new command saves the previous count, including zero. The four FIFO
  slots hold counts 1–4, X holds count 5 and Y holds count 6. CRC supplies
  a constant one. A seventh command stops that counter.
* After each SCL rise both programs reach their low wait by r+3. If SCL
  has already fallen it is still low then, since the next rise is at
  least four clocks away. Otherwise the wait completes on the fall. The
  high wait always follows immediately, so a one-clock low works too.
  There is no timer to drift or expire over byte pauses.

## Host and limits

The host reads complete pairs, splits high byte first, appends the low
byte of the ISR for an odd byte total, and slices by the twelve firmware
counts. The first byte of each slice is the command. No command table or
inference from timing is needed.

The wide RX DMA count starts at 1538. Its remaining count tracks progress
across the 1024-word address wrap. Up to four more pairs can stay in the
RX FIFO. Only the first 514 pairs could ever be overwritten. The host
collects these while the signal runs, using RAM_DATA bursts if available.
A second DMA count after each batch checks that the oldest requested
word was still resident. If that fails the host keeps its verified prefix,
reads the surviving ring after capture, and omits frames crossing the gap.

Up to 2049 total bytes fit even without concurrent draining (including
one odd byte). Larger captures depend on throughput. At the fastest SCL,
a pair arrives every 64 clocks. Twelve maximum frames take about 98,700
clocks. Even uninterrupted 223-clock scalar reads could fetch only about
442 pairs during that time, short of 514. The burst path matters here.

For P complete pairs the usual traffic is P data reads, up to one extra
byte read, 12 count reads, one initial DMA poll and at most one further
poll per nonempty batch plus at most 128 + 4P empty polls. An unverified
batch can add at most P reads. This fits 4W + 64 with W at least 2P + 48.
There are two bank writes and at most two RAM address corrections.

## Checks

From the repository root, for example,

```sh
python3 stranger/st7735/sender.py packed 79
python3 stranger/kit/run_receive.py st7735 stranger/st7735/SIGNAL.txt stranger/st7735/MSGS.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/st7735/check_burst.py full 128
```

I generated clock-by-clock changes from the task sheet. The sender uses
random bytes plus patterns including 00, FF, 55, AA, 80 and 01. Tests
included SDA changing on the previous falling edge and one clock before
the next rise, D/CX changing one tick after a command's final fall,
CSX setup/hold of 1 and 50 clocks, CSX high gaps of 2 and 250 clocks,
and byte pauses of 0 to 100 clocks. I checked exact ordered lists and
the runner's host limits. The table summarizes the cases I sampled.
I repeated short and jittered cases with randomized SRAM startup contents.

| Sender mode | Host delay in clocks | Result |
|---|---:|---|
| empty, fast, middle, wide | 0 or 220 | 12/12, including 12.5 MHz at 25%, 50% and 75% duty |
| sweep, jitter | 0 or 220 | 12/12, periods from 4 to 50 clocks with edge jitter |
| slow, maxslow | 220 | 12/12 at 1 MHz with maximum pauses, including 3084 bytes |
| long | 220 | 12/12 with mixed lengths at 12.5 MHz |
| packed, seed 79 | 220 | 12/12 with eleven 257-byte frames and one command alone at 12.5 MHz |
| ten, seed 2 | 220 | 12/12 with 3084 bytes at 10 MHz |
| ring | 165 | 12/12 with 3083 bytes at 12.5 MHz, including final ISR byte |
| full | 0 | 12/12 with 3084 bytes at 12.5 MHz, 1689 reads and 2 writes |
| full | 220 | 11/12 with 3084 bytes at 12.5 MHz, 1448 reads and 4 writes |

The additional burst check uses the reference model with 220 clocks
added per standalone access and charges 80 clocks per burst plus a
specified number per word. It passed full at 128 and 176 clocks per word
and ring at 160, all with zero host-rule problems. I did not run RTL.

## Manual feedback and decisions

* ISA §2.6, “Clock recovery” and “Timing”, gave the crucial decoder
  behaviour. The hard part was seeing that an NRZ decoder with arbitrary
  sample rate can preserve a pin across a WAIT/IN pair if it samples on
  every transition. A one-clock SCL high defeats a direct IN after WAIT.
  An example of this use would help.
* ISA §3, “WAIT sources”, made me choose alternating level waits. An edge
  wait needs to see the old level during the wait itself, which is too
  late for some of these pulses.
* ISA §§3a and 4 specify DMA, SPI bursts and minimum SPI timing.
  The “Host side” section of programming.md does not state which async
  bench operations support bursts or their cost. I followed the optional
  read_burst convention in pemu.hostapi and tested both paths. Whether
  the judging RTL bench offers sufficiently fast bursts remains unknown.
* I relied on the specified twelve frames and no clocks outside writes.
  CSX gates the second group and D/CX marks commands. There is no
  resynchronization for malformed traffic or partial bytes.
