# QUARUN receiver

**Claimed grade — pass** for the sender-generated message test in TASK.md.
All payload lengths and byte values are supported. The host drains two
FIFOs, reads firmware status and copies whole bytes into lists.

| Engine | Program | Words | Function |
|---|---|---:|---|
| 0 | frame.pasm | 32 | Detect edges, parse runs, remove stuff, pack bytes and feed engine 1 |
| 1 | check.pasm | 32 | Check CRC and alignment, report length and range status |
| 2 | timer.pasm | 32 | Generate class windows, time opening and idle |
| Total | | 96 | Does not fit a shared 32-word block |

All programs start at word 0 with divider 0. I would have used TIME and
subtraction to measure runs, timed waits for recovery, the CRC unit for the
check and packet RAM with DMA to buffer slow reads. Instead I used delays,
level waits, a bitwise CRC program and paired bytes in the four-word FIFO.

## Timing and pin decisions

I took listen-only to apply to the QUARUN wire. DATA on ui_in[0], engine
input 8, stays undriven. The eight spare bidirectional pads must be free.
I enable them in setup to connect the engines. Global loopback would also
replace DATA. GPIO 0–4 carry a timer code, 5 is the edge strobe, 6 carries
serial data and 7 qualifies it. A one on 6 with 7 low marks end of frame.

Offsets below are from the DATA edge as seen by engine 0. It alternates
level waits, snapshots the code at +1, holds the strobe high at +1 through
+27 and drops it at +28. The timer sees that fall at +31. A GPIO write
reaches the other engine three clocks later, so writing at n−2 supplies
the code read at n+1 for a run of length n.

| Samples | Timer output interval | Code | Meaning |
|---|---|---:|---|
| 43–57 | 41–55 | 4 | 00, stuff or tail |
| 91–109 | 89–107 | 9 | 01 |
| 139–161 | 137–159 | 26 | 10 |
| 187–213 | 185–211 | 2 | Pending 11 or close |

The timer uses code 11 between windows and checks the strobe at 61, 113,
165 and 217. Even for 187 clocks the strobe is high at 217 and its fall
is visible at 218. The next run is timed afresh from that fall. Opening
uses code 6 only in the two long windows. After closing and low level,
the timer restores code 6 at +598 to accept idle of exactly 600 clocks.

The low four code bits dispatch directly to instructions. Y is zero for
ordinary data, underflows on the first long run and is 1 after closing.
A short run after a pending long emits 11, a second long closes. The
latest return to a level wait is +42, before a 43-clock run ends. Engine
0 shifts two bits at a time into ISR, MSB first. Each autopush contains
two bytes. Closing pushes once more, carrying either the unpaired check
byte or an empty word.

Engine 1 consumes flag 0 for each bit. It shifts OSR once and for nonzero
feedback rebuilds the high byte by inverting bit 5 and bits 3–0. The
longest bit path takes 20 clocks. Feeding the transmitted CRC too must
give zero. OUT moves the remainder to ISR and leaves OSR clear for the
next frame. Appending the low three count bits checks alignment along
with the remainder. Flag 7 reports failure, 6 reports a parse or timing
error and 5 marks an unfinished frame.

The counter starts at 8 and decrements per bit including the check. Its
complement is payload bits minus one. Thus the length word has an error
field in bits 15–7 for underflow or overflow, payload bytes minus one in
6–3 and three ones at the bottom for a whole byte. Empty reads give zero.
The host uses the length field to copy payload and skip check and padding.

## Service and limitations

I poll engine 0 every 1,000 clocks including bus time. Eight minimum runs
take 344 clocks. I defer reading engine 1 when draining three or more
words. Four accesses at 223 clocks fit in 892 clocks. The frame boundary
gives the length FIFO time to drain. There are no receive writes.

TASK.md gives no maximum idle. Without DMA or a host interrupt wait I
cannot guarantee reception across arbitrarily long silence before or
between messages. I stop polling once all requested frames are collected.
A conservative cutoff returns [] if polling would risk exceeding the read
budget. For k messages and d data words so far, W is at least
max(5k, 2d+k), since b payload bytes produce ceil(b/2)+1 words.

TASK.md gives no JSON representation for a bad capture. I return [] on
firmware error and allow the held final low to complete idle detection.
An all-idle request also returns []. A glitch that changes level and
returns while the frame engine is busy can escape detection. A malformed
or truncated frame can strand a level wait. I treat the capture as invalid
and cannot guarantee resynchronization after every error.

## Verification

From the repository root I ran the following, varying the generator mode
and seed and also omitting the slow option for normal host speed.

```sh
python3 stranger/f04a/generate.py sweep
python3 stranger/kit/pio_check.py stranger/kit/run_receive.py f04a stranger/f04a/SIGNAL.txt stranger/f04a/MSGS.json --slow 220
python3 stranger/f04a/negative.py
```

- The sender checks both published CRC examples. Nominal reception
  returned [[242], [1, 2, 3]].
- With --slow 220 and seed 123, min, max, fast, slow, windows and random
  each matched 16/16 messages covering lengths 1–16. Fast and slow use
  48.5 and 51.5 clocks per unit with independently jittered edges within
  ±2 clocks. Windows draws each run independently. I also ran min, max,
  fast, slow and windows at normal host speed with seed 97531. Gaps tested
  were 600 and random draws from 1,000–4,000 clocks.
- Sweep sends all 256 byte values and cycles through every integer in
  each window with 600-clock gaps. Both host speeds matched 16/16,
  using 455 reads at slow speed and 457 at normal speed out of 1,344.
  The separate bytes case at minimum timing matched 16/16 at slow speed.
- Slow-host stress cases matched 12/12 maximum-length zero messages,
  16/16 single zero bytes and 8/8 maximum-length all-FF messages.
  All these runs reported zero receive writes, rules OK and PLAIN-PIO
  RULE OK. I tested all-idle through rxcommon.run with a fixed DATA mask
  since run_receive.py infers the mask and rejects an all-zero file.
- negative.py saw [] for 21 malformed cases including both neighbors of
  each window, bad CRC, missing stuff, wrong tail, short idle, truncation,
  misalignment and length errors. It gives the runner a placeholder
  message, so a mismatch with that message is intentional.
- Tests used the reference model. I did not run RTL or the hidden judge.

## Manual feedback

ISA section 1, Input synchronizer and Loopback mode, gives the input delay
and internal loopback delay. A worked example of another engine reading
a driven bidirectional pad in normal mode would have saved a boundary
error. I initially counted two clocks. The model trace and sw/pemu/bench.py
showed that the new pad value is first sampled on the following clock,
then passes through the two flops.

ISA section 2.1, Enable, restart and step, explains restart timing. I
checked Engine.restart in sw/pemu/model.py to confirm OSR starts at zero.
In programming.md, Test bench, the description of start(mask) as simultaneous
needs a qualification for engine 2. sw/pemu/host.py enables it in a second
write. I rely on setup idle and the first strobe for synchronization. The
snapshot and pop rules in ISA section 4 helped budget slow host accesses.
