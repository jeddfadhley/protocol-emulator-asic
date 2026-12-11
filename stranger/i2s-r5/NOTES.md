# I2S transmitter (Philips format, clock master): notes

## Claimed grade: **pass**

The firmware makes every edge of SCK, WS and SD. The host does only this:
- It splits each signed 32-bit sample into two 16-bit halves (two's
  complement, high half first). That is "split into words" as TASK.md allows.
- It writes them into packet RAM.
- It starts DMA channel 0 with one register write.

The host computes no bits, timing or WS.

## Programs

| File | Instructions | Engine |
|------|--------------|--------|
| `i2s_tx.pasm` | 15 (3 start-up + 12 in the wrap loop) | engine 0, CLKDIV 0 |

How it works:
- **Clock and pins.** CLKDIV is 0, so one tick is one 20 ns clock. Side-set
  has two bits: bit 0 is SCK (pin 8) and bit 1 is WS (pin 9). `out pins, 1`
  drives SD (pin 10).
- **Bit timing.** Each bit period is 16 clocks (3.125 MHz, +1.7 %): 8 low,
  then 8 high. SD and WS change on the same clock that SCK falls, which is
  8 clocks after the previous rising edge (the limit is 11). They never
  change on a rising clock.
- **Lead period.** At start-up the program runs `pull block`, so it waits
  for the first message's data. Only then does it make the single lead
  period with WS low. This keeps the stream from pausing after the lead,
  before the first word.
- **WS changes.** WS changes on the LSB period of each word. To do this, the
  last bit of each word is unrolled out of the bit loop with the next WS
  level in its side-set.
- **Feeding data.** Autopull is on with threshold 16, MSB first.
  - In `send()`, the host writes the message's 4n words into one of two
    packet-RAM areas (word 0 or word 64, used in turn).
  - It waits until DMA0's COUNT is 0, meaning the previous message is
    entirely inside the engine.
  - It then writes `DMA0` (short form).
  - The DMA refills the TX FIFO at wire speed, so the FIFO can only run dry
    after a message's last word.
- **Stopping between messages.** When the FIFO is dry, the autopull `out` of
  the next left MSB stalls. Its side-set holds SCK low and WS low on every
  stalled tick, and SD holds. When data arrives, SD changes on the clock the
  `out` completes, 8 clocks before the next rising edge (at least 3 are
  required).
- **Host words.** Each message uses 4n + 2 writes (RAM_ADDR, 4n data words,
  DMA0); the limit is 8n + 4. `finish()` uses 0 writes. It polls (reads
  only) until the DMA is idle, the TX FIFO is empty and the engine is
  stalled at the wrap target (PC 3). At that point the last LSB period has
  had its rising edge and SCK is low.
- **Host speed.** The design does not depend on how fast the host is. A
  slow host (the RTL over SPI) only adds pauses at message boundaries, which
  TASK.md allows.

## How I checked the waveform

I wrote `check_i2s.py` (in this folder) from TASK.md. It reads a trace from
`run_handin.py --trace` and checks:
- **Rising edges:** exactly 1 + 64 × frames.
- **Period:** 15–17 clocks, except pauses, which are allowed only after the
  last LSB of a message.
- **SCK:** high and low times are each at least 6 clocks. SCK is low at the
  end.
- **When WS/SD change:** never on a rising clock. Otherwise at most 11
  clocks after the previous rising edge, or, after a pause, at least
  3 clocks before the next one. No change after the last rising edge.
- **Lead:** WS is low on the lead period.
- **Data:** it decodes every sample (SD at each rising edge, MSB first,
  signed). WS must be 0 on left bits 31..1, 1 on the left LSB and right
  bits 31..1, and 0 on the right LSB. The decoded values are compared with
  the messages.

Runs (all OK, host rule OK):
- `run_handin.py` with 6 random messages (31 frames; extremes, 0, −1 and
  alternating patterns mixed in). Also a set with
  `[-2147483648, 2147483647]`, 8 × `[0, -1]` and the reverse extremes.
- Results: every period 16 clocks, high time 8.
- The same runs with `PEMU_MEMINIT=random:7` (random power-up memory).
- `.tmp/run_pause.py`: the same runner with random idle time (0–9000
  clocks) before each `send()`, which forces SCK to stop between messages.
  4 seeds × 10 messages plus the extremes set; pauses occurred and passed
  the after-pause rules.
- Mutation check: flipping one SD level, or moving one edge by 4 clocks,
  makes the checker report errors.

Not checked: the RTL. There is none here. The design relies only on
documented timing: side-set and `out` act on the tick, stalled ticks drive
the side-set, and the DMA lands one word per clock.

## What was hard, missing or unclear in the manual

- programming.md, "Assembler": `python3 -m pemu.asm --timing` fails here
  with `No module named 'pemu.timing'`. I counted ticks by hand and checked
  them on the trace instead.
- isa.md, section 3 "Pin writes" / 2.1: it is not stated directly which
  side-set bit goes to which pin. I took bit k → `SIDE_BASE + k` from
  `write_pins` in the model, and the trace confirms it.
- isa.md 3a: the short-form `DMA0` read gives COUNT in [14:7]. I used it as
  the "previous message fully handed to the FIFO" test. That rests on "a
  channel is active while COUNT is non-zero".

Decisions I was unsure about:
- **Lead period after start-up.** I tie the lead period to the arrival of
  the first message's data rather than making it in `setup()`. This avoids
  a possible "pause not between messages" ruling between the lead and the
  first MSB.
- **Pause rules.** I read TASK.md as follows: after a pause, the change to a
  message's first MSB does not have to come within 11 clocks of the previous
  rising edge (that is impossible when the data is not known yet). It only
  has to come at least 3 clocks before the next rising edge, which is what
  "After a pause, ..." says. My design gives 8.
- **Unused pins.** Pins 11–14 are left as they are. Pins 8–10 are cleared to
  low in `setup()`.
