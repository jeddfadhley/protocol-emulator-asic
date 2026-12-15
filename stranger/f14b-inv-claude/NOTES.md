# f14b — SEESAW sender: notes

## Claimed grade: **pass**

The firmware does all of the signalling: the pulses, the A/B alternation, the
2-bit gap symbols (MSB pair first), framing with the trailing check byte, the
end gap and the idle of at least 2500 samples between messages. It also
**computes the check byte on chip**. The host's only job is to hand over the
message: the word `n` (the number of bytes) followed by the `n` byte values,
which it writes into packet RAM and DMA channel 0 copies into engine 0's TX
FIFO.

Host words per message: `RAM_ADDR` + (1 + n) × `RAM_DATA` + `DMA0` = **n + 3**
(the limit is n + 4). `finish()` makes no writes; it only reads, to wait until
the last message is out.

**Decision (unsure):** I count `n` as one of the message's values (the length
of the JSON list), not as host help. The firmware needs it to know where the
message ends, and it also uses it as the check's start value, `c = n`. The
host never computes timing, symbols or the check.

## Programs

| File | Engine | Instructions |
|---|---|---|
| `seesaw_tx.pasm` | 0 | **53 words** (one page, origin 0, CLKDIV 0) |

How it works (CLKDIV 0, so 1 tick = 1 clock = 1 sample):

- **Pins.** `set pins` with SET_BASE 0 and SET_COUNT 2: `set pins, 1` drives A,
  `set pins, 2` drives B and `set pins, 0` makes a gap. Since one instruction
  writes both wires, v = 3 can never happen.
- **Pulse.** Exactly 40 ticks from `set pins, 1|2` to `set pins, 0`. Every
  branch path through the A pulse (byte boundary loading data, byte boundary
  loading the check, mid-byte, end of message) is padded to the same 40 ticks.
- **Gap.** 59 fixed ticks, then a loop of 75 ticks for each unit of the symbol
  in X, then the exit jump: 60 + 75·s.
- **Bytes.** After the first A pulse every byte uses the pulses B A B A, so A
  pulses end bytes. `jmp !osre` (PULL_THRESH 16) tells a byte boundary from
  mid-byte, and Y counts the n + 1 bytes (data plus check).
- **Check byte on chip.** The CRC unit is set to CRCPOLY = 0x0100 with
  SHIFT.CRC_OUT. On CRC[15:8] each `out …, 1` then does
  `c = (c<<1 | (c7 ^ bit)) & 255`. Feeding a single 0 bit gives
  `rotate_left_8(c, 1)`, and feeding the 8 data bits MSB first gives `c ^ b`.
  - Each data byte is pulled as 0x00bb. `out null, 7` drops 7 of the zero bits
    without feeding the CRC (n ≠ 1). `out null, 1` feeds the eighth zero, which
    is the rotate. The symbol extraction (`out x,1` / `out isr,1`) then feeds
    the 8 data bits.
  - The CRC starts as n << 8, built with `in osr, 8` under IN_RIGHT.
  - The check byte is moved CRC → ISR → `in null, 8` → OSR, then sent by the
    same code as a data byte.

## How I checked the waveform against TASK.md

1. **Strict decoder.** I wrote `check.py` from the spec's "Errors" section:
   - runs of v = A + 2B;
   - first run idle, last run v = 0 and at least 1500;
   - v = 3, pulse windows 25–55, no pulse directly after a pulse;
   - gap windows for the four symbols and E;
   - A/B parity of every pulse;
   - number of symbols a multiple of 4 between 8 and 68;
   - check byte, using its own `rotl`/XOR code.

   It also prints the min and max length seen for each run class.
2. **Worked example.** `[18, 196]` on `run_tx.py --trace` gives rising edges,
   relative to the first, at 0, 100, 275, 375, 625, 950, 1050, 1225, 1325,
   1650, 1900, 2150 and 2250, with the last fall at 2290. This is identical to
   TASK.md's example, check byte 0xE8 included.
3. **Random and edge-case messages through `run_tx.py`.**
   - Sets: `rand.json` (lengths 1 and 16, all 0x00 / 0xFF / 0xAA, plus random),
     `long.json` (16 × 16 bytes) and `rand2.json`.
   - Result: all PASS, host rule OK. Every pulse is exactly 40, every gap
     exactly 60, 135, 210 or 285, and E between messages is at least 3113.
4. **Slow host.** `slowhost.py` makes every host access take about 220 clocks
   (and also 1000), like SPI on the RTL. All sets still PASS with the same
   exact durations. The DMA feeds every message's words before they are
   needed, and the engine waits only at its `pull` between messages, during
   the idle.
5. **Negative test.** Corrupted runs make `check.py` report errors.

## Hard, missing or unclear in the manual

- **XOR.** isa.md §3, "MOV destinations and ops", and §2.5 list no XOR or AND,
  and the spec's check needs XOR. I found the CRC trick above by reading §2.3
  (CRC unit) closely. The manual could say that the CRC unit doubles as a
  shift/XOR engine.
- **Which OUTs feed the CRC.** §2.3 says "every completed `OUT dst, 1`". I
  relied on this meaning that only OUTs with a count of 1 feed it, and that
  `out null, 1` counts too. I confirmed both in `sw/pemu/model.py`
  (`crc_out and n == 1`, for any destination).
- **Host loading of more than one value.** programming.md's "Host side" shows
  only a single FIFO push. Using DMA so the engine never stalls mid-message
  came from isa.md §3a and the Tips list.
- **Engine-0 PC register.** The address 0x76 for PC0 is only in the register
  map. `finish()` uses it together with STATUS (TX level, STALLED) to know the
  last message is fully out.
- **`--timing` crashes.** The `--timing` option mentioned in programming.md
  fails here (`pemu.timing` is missing), so I counted ticks by hand and
  checked them on the trace.
- **Unsure:** whether the length word counts as a "value" rather than help
  (see above). I did not run the RTL. The program uses no feature whose
  timing depends on the host or on other engines during a message, so the
  manual's latency table (§2.1) says the RTL should match the model.
