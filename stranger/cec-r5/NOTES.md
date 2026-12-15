# HDMI-CEC initiator on Chronium: notes

## Claimed grade: **pass**

The firmware makes the whole waveform: start bit, every bit's timing, the EOM bit (it
computes it from a block counter), the ACK bit sent as logical 1, and the signal free
time between frames. The host passes only the message's fields: one word
`len(data) << 8 | src << 4 | dst`, then one word per data byte (byte in bits 7..0).
That is len(data) + 1 words per message (limit len(data) + 5), and 0 words in finish().
The host does not write pin registers after setup().

## Programs

| File | Engine | Instructions |
|---|---|---|
| `cec_tx.pasm` | 0 | 45 (one page, origin 0) |

Configuration: CLKDIV 999, so 1 tick = 1000 clocks = 20 µs at 50 MHz. SET_BASE 0,
SET_COUNT 1. PIN_OUT stays at its reset value 0, so `set pindirs, 1` pulls the line low
and `set pindirs, 0` releases it (open drain, never driven high). Shifts are MSB-first,
with no autopull and PULL_THRESH 16. `jmp !osre` counts the 10 bits of a block: the
firmware builds 8 information bits, EOM and ACK=1 in ISR, copies them to OSR and drops 6
stale bits.

The nominal timings, all exact multiples of the 20 µs tick:

| Item | Value |
|---|---|
| Start bit | low 3.7 ms, period 4.5 ms |
| Bit "1" | low 0.6 ms, period 2.4 ms |
| Bit "0" | low 1.5 ms, period 2.4 ms |
| ACK bit's falling edge to the next start bit's falling edge | 19.76 ms (limit 19.2) |
| Clock 0 to the first start bit | 18.2 ms (limit 12) |

Every path is counted tick by tick in the comments of `cec_tx.pasm`, including the
between-block path where the next byte is pulled and built during the ACK bit's high time.
The firmware never reads the line, so a follower holding ACK low for 1.5 ms cannot move
any edge. The period is counted from the ACK bit's own falling edge, as TASK.md asks.

## How I checked the waveform

- `check.py` is a decoder and limit checker I wrote from TASK.md. It finds start bits,
  classifies bits by their low time, groups them into 10-bit blocks, stops a frame at
  EOM, and checks every limit in TASK.md: the start low time and period, bit low times
  and periods, 19.2 ms of free time from each ACK falling edge, 12 ms before the first
  frame, EOM on the last block only, and at most 16 blocks. It then compares the decoded
  bytes with the messages.
- `stranger/kit/run_handin.py` with 5 messages from `mkmsgs.py` (seed 1): a broadcast,
  a polling message, data lengths up to 15, and src 15. The result was host rule OK,
  37 M clocks, and the checker found all 5 frames with no errors.
- `run_follower.py` is the same run plus a follower model on pin 0 that pulls the ACK
  low for 1.5 ms on directly addressed frames. It ran 3 messages (direct with data,
  broadcast, direct polling). The checker found the ACKs read 0 on direct frames and 1
  on broadcast, with no errors and no change to the initiator's timing.
- Across both traces, the measured lows are only 30000, 75000 and 185000 clocks
  (75001 when the follower stretches an ACK). The fall-to-fall times are only 120000,
  225000 and 988000 clocks.

I did not run the hand-in on the RTL. I rely on the statement that the model matches
the RTL on every clock. The firmware's timing does not depend on host traffic: once
pulled, a frame's words are used without waiting. The host keeps the 4-word TX FIFO
topped up during a frame by polling STATUS every 2000 clocks, and a block takes
120,000 clocks.

## Manual: what was hard, missing or unclear

- programming.md "Instructions": `nop` is `mov y, y`. That was fine here, but it is easy
  to miss that it is not a free no-op if Y were ever an output.
- isa.md 2.5 has `skip` conditions on X versus Y but not `y == 0`. I got EOM = (Y == 0)
  with `set x, 0` / `skip x!=y` / `set x, 1`. A direct `!y` condition for skip is
  missing (it exists only for jmp).
- isa.md 2.4 and "Sources": `in x, 8` takes the low 8 bits of X. That `out y, 8` after a
  `pull` takes the *top* 8 bits (shift left) is stated, but I had to piece it together
  from 2.4.
- isa.md 2.1 / register map: whether the PC0 register (0x76) is the raw PC or
  ORIGIN-adjusted is not stated. I load at origin 0, so it does not matter here; finish()
  compares it with label addresses.
- `hostapi.send()` polls at most 100,000 times (3 clocks each, about 6 ms). That is far
  shorter than one CEC block (24 ms), so I wrote my own push loop that waits between
  polls.

## Decisions I was unsure about

- **Host words.** `len(data)` is sent in the header word. I take it as a field of the
  message (its structure), not protocol work. The EOM bit is computed on chip from it.
- **Timing targets.** I aimed at nominal timings everywhere. I kept the free time
  slightly above the minimum (19.76 ms against 19.2) as margin, at little cost in run time.
- **Arbitration.** The firmware does not check the line before sending and does not
  arbitrate or retransmit. TASK.md says no retransmission is ever needed and that the
  only other drivers are followers acknowledging.
- **finish().** It returns once the TX FIFO is empty and the engine is back in its
  free-time wait, plus 3 ms, so the last ACK bit's period is fully recorded.
