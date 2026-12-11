# onewire_link (1-Wire master, writes) — notes

## Claimed grade: **pass**

The firmware makes all of the signalling: the reset, the released wait through
the presence pulse, and one write slot per bit, LSB first. The host passes
only the message: one word holding (number of bits − 1) and then the bytes,
two per FIFO word (first byte in the low half, odd last byte padded with 0).
That is 1 + ceil(n/2) words per message, below the limit of n + 4. The bit
count is the message length (8 × bytes). I count it as a field of the message
and not as protocol work.

## Programs

- `onewire_tx.pasm`: **13 instructions**, engine 0, CLKDIV 249 (1 tick = 5 µs
  at 50 MHz). `.side_set 1 pindirs` on pin 0 with PIN_OUT[0] = 0 gives open
  drain: side 1 pulls the line low, side 0 releases it. It never drives the line high.
  OUT_RIGHT and autopull at 16.

Timing (ticks are 5 µs, all exact on the model):

| item | firmware | TASK.md limit |
|---|---|---|
| reset low | 101 ticks = 505 µs | 480–960 µs |
| release → first slot fall | 102 ticks = 510 µs | ≥ 481 µs |
| write-1 low | 1 tick = 5 µs | 1 ≤ t < 15 µs |
| write-0 low | 13 ticks = 65 µs | 60 ≤ t < 120 µs |
| slot (fall to fall) | 15 ticks = 75 µs | ≥ 61 µs |
| release between lows | ≥ 10 µs | ≥ 1 µs |

If the TX FIFO is empty, the program stalls only at `pull` (between messages)
or at `out y, 1`. Both run with the line released and before a slot's falling
edge, so a slow host (for example SPI on the RTL) can only make the idle or
recovery time longer. That is allowed. Worst case run (240 bytes): about 156 ms
of 547 ms.

`finish()` polls STATUS/PC0 (reads are free) until the engine is back at word 0,
stalled with an empty TX FIFO. That means the last slot has finished and the line is released.

## How I checked the waveform

- `check.py` (in this folder, my own, not the judge). It runs handin.py through
  `r5common.run` exactly as run_handin.py does, with a **slave model attached**.
  The model answers ≥ 400 µs low + release with a 30 µs wait and a 120 µs
  presence pulse; the local runner attaches no slave. The checker records the
  line every clock and decodes it from TASK.md: lows ≥ 400 µs are resets,
  1–15 µs are 1s, 60–120 µs are 0s, LSB first. It compares the bytes with the
  messages and checks every limit in the table, the ≥ 1 µs release between
  lows, the presence after every reset, the line being high at the start and
  end, and the host-word rule. 3 random runs of 12 messages (164, 213 and 240
  bytes, including `[0xCC]` alone and a 36-byte message of 0xFF) passed with no
  problems. The only low widths seen were 5, 65 and 505 µs.
- `stranger/kit/run_handin.py ... --trace`: host rule OK. I also read the edge
  list of `[0xCC,0x01]`, `[0xA5]` by hand: 0xCC goes out as 0,0,1,1,0,0,1,1.

## Manual: hard, missing or unclear

- programming.md "Assembler": `python3 -m pemu.asm --timing` fails
  (`No module named 'pemu.timing'`) in this copy. I counted ticks by hand and
  measured them on the model.
- isa.md "MOV destinations" / "PUSH / PULL": "count 0" for the OSR means *full*
  (16 bits left) and 16 means empty. That is easy to misread. I avoided it by
  using an explicit `pull block` for each message's header, which also throws
  away the unused padding byte of an odd-length message.
- programming.md "Tips" mentions `onewire.pasm` and isa.md cites tests and
  programs that are not in this copy. As instructed, I did not look for them.
- With `.side_set 1` the delay field is only 4 bits (0–15). That is why I chose
  a 5 µs tick rather than a 1 µs tick.

## Decisions I was unsure of

- I do not sample the presence pulse. The task says the master stays released
  and the judge only checks that presence is visible. The firmware waits a fixed
  510 µs, which covers the slave's 30 + 120 µs (and the DS18B20's worst case of
  60 + 240 µs).
- Slot timing: write-1 low 5 µs and write-0 low 65 µs, with a 75 µs slot.
  These are well inside every limit and close to AN126's standard values (6/64/70 µs).
