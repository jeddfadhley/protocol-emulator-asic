# f04a QUARUN receiver: notes

**Claimed grade: pass.** The firmware times the runs, classifies them, removes the
stuff runs, finds the flags, builds the bytes, strips the check byte and checks the
CRC-8. The host only pops words from engine 0's RX FIFO.

## Programs

| engine | file | words | job |
|---|---|---|---|
| 2 | runs.pasm | 32 | run lengths, 4 classes, destuffing, flags, idle |
| 1 | crc.pasm | 31 | CRC-8 over the whole frame, verdict on a pin |
| 0 | bytes.pasm | 25 | bytes, holds back the check byte, whole-byte check, end word |

Sum 88 words. They would **not** fit one shared 32-word PIO block.

- The engines are joined by uio pins 0, 1 (symbol), 3 (flag/idle marker), 4 (CRC
  verdict) and event flags 0 and 1. The host sets PIN_OE = 0x1F once, in `setup()`.
  uio 2 is enabled but unused. No signal pin is driven.
- Words to the host: `0x100 | byte` for each payload byte, then one end word below
  0x100 with bit 4 = 1 if the firmware found the frame good. 0 means "FIFO empty".
  The host appends bytes, keeps the list on a good end word and discards it on a bad one.
- Constants the host puts in Y during `setup()`: 197 (run counter preset) and 0x0303
  (engine 1's ISR after any good frame).
- CRC: engine 1 divides payload + check byte by the polynomial, so a good frame leaves 0.
  The closing flag's first 4U run arrives as one extra symbol 3, so the value tested is 3.
  It takes at most 38 clocks a symbol by instruction count; the shortest run is 43.
- Run timing: one count per 3 clocks. Presets 196-199 decode every run at the inclusive
  ends of all four class windows; 195 and 200 do not. 197 is used.

## Where it is more lenient than the spec (invalid signals only)

- Class windows are not exact. Runs between two windows are given to one of the
  neighbouring classes, and runs over 4U alias into some class; there is no timing error.
- A low run counts as idle from between 605 and 610 samples in my test, not exactly 600
  (a sender gives at least about 970).
- The verdict comes at the closing flag, so the tail being 1U and the idle after it
  being >= 600 samples are not checked.
- More than 17 bytes is not rejected. A one-byte frame 0x00 gets a good end word with no
  bytes, and the host ignores it.
- A frame cut off by idle is closed with an end word and normally fails the byte-count or
  CRC check. That is not a certainty: it is not flagged as "cut off" as such.

## How I checked it

All on the model with my own sender, `gen.py`, which also has an independent decoder
written from TASK.md's receiver rules; every test signal is decoded by it first. It
reproduces the spec's CRC examples (0xF2 -> 0x86, [1,2,3] -> 0x82). I could not run the RTL.

`python3 stranger/f04a/sweep.py timing` (8-16 messages a signal), final firmware, two
seed sets: see "Results". It covers

- rate -3 %, 0, +3 % with +-2 samples of jitter on every edge, and +1 % with long gaps;
- every run at the low end, at the high end, at a random end, or anywhere in its window;
- random messages, one-byte messages, 16 x 0x00, 16 x 0xFF, mostly-zero messages;
- gaps from 630 to 20,000 samples; host accesses undelayed and with 220 clocks added.

`sweep.py errors` puts a damaged frame between two good ones; `sweep.py idle` finds the
idle threshold; `sweep.py preset` finds the usable presets (first version, preset 199).
`pio_check.py` prints PLAIN-PIO RULE: OK, with and without `--slow 220`.

### Results

- timing: 146 of 146 signals right with seeds from 0, and 146 of 146 with `SEED=5000`.
- damaged frames dropped with both neighbours right: wrong check byte 8 of 8; missing
  stuff run 12 of 12; wrong symbol count 5 of 5; frame cut off 16 of 16; one-byte
  frame 1 of 1; one run at a length outside its window 6 of 10 (the other 4 were
  accepted or disturbed a neighbour: the leniency above).
- idle threshold: 605 samples not idle, 610 idle (tested in steps of 5).

## Host read limit

The host polls by popping, with no STATUS reads and no writes. It spaces polls of an empty
FIFO from the time left and the reads still allowed (200 clocks at least). The highest use I
saw was 97 % of the limit. Gaps much longer than those tested would force slower polling,
and a dense 16-byte message could then overflow the 4-word FIFO.

## Unavailable items I would have used

- `mov x, x + time` and `skip x<y`: exact run lengths and windows. Instead: a 3-clock
  `jmp x--` / `jmp pin` loop whose count bits are the symbol.
- The CRC unit: instead, 31 words of shift-and-invert.
- `wait ... timeout`: idle detection. Instead, the run counter reaching 0.
- DMA and packet RAM: the RX FIFO is only 4 words deep, so the host must poll steadily.

## The manual

- No hard gaps. isa.md section 1 says pins 0-7 read `uio_in`; that an engine can read back
  a uio pin another engine drives (outside loopback) is not said outright. I took it from
  `resolve()` in sw/pemu/periph.py, and the design depends on it.
- isa.md 2.4 / section 3: using the OSR count with `jmp !osre` as a loop counter works, but
  has to be pieced together from "MOV OSR: count = 0" and the threshold rule.
- TASK.md says firmware does "framing and checks" but not whether every listed error must be
  rejected for a pass. I decided that valid captures must be exact and that error checks
  come as far as the words allow; the omissions are listed above.
