# SAE J1850 VPW 1X receiver on Chronium: notes

## Claimed grade: pass

The firmware does all of the receiving. It finds every edge, times each
symbol, classifies it (short, long or SOF), turns it into a bit, puts the
bits together into bytes, checks the J1850 CRC-8 with the CRC unit and
detects EOF. The host only does four things: it follows the DMA address,
reads the words, splits them at the firmware's end-of-frame markers and
arranges the bytes into header, data and CRC. It drops the CRC byte and any
frame the firmware marked bad.

## Programs

| File | Engine | Instructions |
|---|---|---|
| `j1850_rx.pasm` | 0 | 59 words (one page, origin 0, trap at word 49) |

Configuration (`handin.py`):
- CLKDIV 49, so 1 tick = 1 µs.
- IN_BASE = JMP_PIN = 8 (ui_in[0]).
- MSB-first IN with autopush at 8 bits.
- CRC_IN with CRCPOLY 0x1D00 (x^8+x^4+x^3+x^2+1, left-justified).
- TIMEOUT 185.
- DMA channel 0 in RX mode at RAM word 0, with COUNT 0x7FF (a ring over the whole packet RAM).

The chip never drives a pin. PIN_OE stays 0, and the program has no `set pins`, `out pins` or side-set.

## How it works

- **Timing a symbol.** After every edge wait the same three instructions
  run: `mov x, osr` / `mov osr, ~time` / `mov x, x + time`. OSR holds
  ~(start time), so X becomes the symbol width in µs. The read slots are
  the same at both ends, so the fixed offset cancels.
- **Classifying.** The thresholds are built in Y with `set` plus doublings:
  - short/long at 96 µs (window: short ≤ 79, long ≥ 112);
  - long/SOF at 160 µs (window: long ≤ 145, SOF ≥ 182).
  - A `skip` either leaves Y at 96 (LSB 0) or sets Y = 1, and `in y, 1` then
    feeds the bit to both the ISR and the CRC.
  - Bit = long XOR active.
- **SOF.** An active pulse of 160 µs or more starts a frame. The firmware
  clears the ISR and presets CRC = 0xFF00 (as `~0x00FF`). An active pulse
  that short of 160 µs while idle is ignored. A SOF-length active symbol
  inside a frame restarts the frame.
- **EOF.** The passive wait has `timeout`. TIMEOUT 185 plus about 17 ticks
  of processing means the trap fires about 200 µs after the falling edge.
  That is above the longest passive data symbol (145) and below the
  minimum IFS (300). TASK.md's Tv4 is 239 µs. I chose about 200 µs because
  anything between 145 and 300 separates the cases here.
  - In the trap handler, the firmware compares the CRC register with the
    J1850 residue 0xC400 (that is, 0xC4 left-justified; `::0x0023`).
  - It then pushes marker 0xFFFF (CRC good) or 0x3BFF (CRC bad). Byte words
    are 0x0000-0x00FF, so neither marker can be mistaken for a byte.
- **Timing slack.**
  - The longest path from an edge back to the next edge wait is 19 ticks
    (SOF, then frame init). The shortest symbol is 49 µs.
  - DMA empties the FIFO within clocks. The host polls the DMA address once
    per millisecond, so the slow SPI port (220 clocks per access) does not
    matter.
- **Host budget.** Each poll costs 1 read, and each word costs 1 read.
  - A message gives (bytes + 2) words, which is at most W − 2.
  - A message lasts at most about 15 ms, so it takes at most 16 polls, and
    4W ≥ 32 per message.
  - Writes during receive() are 0.

## How I checked it

- **Generator.** `gen.py` writes signals following TASK.md.
  - SOF, then the bytes MSB first with alternating passive and active
    symbols, plus the CRC-8.
  - The CRC function reproduces TASK.md's example `68 6A F1 01 00 -> 17`.
  - The bus idles 300-600 µs before the first SOF and between frames.
  - h0 is drawn with H = 0, K = 1 and any priority/Y/ZZ. h1, h2 and the
    1-8 data bytes are random. Seed 0 also includes TASK.md's example
    message.
- **Runs.** Everything went through `stranger/kit/run_receive.py`, with no
  slow-down and with `--slow 220`.
- **Timing modes.** Each run uses 8 messages per signal:
  - `rand`: every symbol drawn independently, uniform in its window;
  - `fast`: every symbol at its window minimum (49 / 112 / 182);
  - `slow`: every symbol at its window maximum (79 / 145 / 218);
  - `mixA`: active symbols at the maximum, passive at the minimum;
  - `mixB`: the opposite of `mixA`.
- **Results.** I ran 4 seeds per mode (fewer for `fast`, see below), at
  both host speeds, plus single-message signals. Every run that finished
  returned all its messages right, in order, with no rule broken. This covers the whole timing range of TASK.md,
  including both ends of every window and the IFS range of 300-600 µs.

**Results** (each line is one signal of 8 messages; "slow" means `--slow 220`):

| Mode | Runs | Passed |
|---|---|---|
| `rand` | seeds 1-4, both host speeds | 8/8 runs |
| `fast` | seeds 1-2, both host speeds; seed 3 at normal speed | 5/5 runs |
| `slow` | seeds 1-4, both host speeds | 8/8 runs |
| `mixA` | seeds 1-4, both host speeds | 8/8 runs |
| `mixB` | seeds 1-4, both host speeds | 8/8 runs |
| Example message (seed 0, 3 messages) | normal speed | 1/1 run |
| One message, `fast` and `slow` | `--slow 220` | 2/2 runs |

- **Missing runs.** The first sweep hit the session's command time limit
  partway through `fast`. Seed 3 with `--slow 220` and seed 4 were not
  run. `fast` was not rerun because the other modes cover the same code.
- **Host traffic.** Reads during receive() were 125-166, against limits of
  428-476. Writes were 0.
- **Not checked.** None of this ran on the RTL. The `--slow 220` runs only
  stand in for its SPI port.

## Hard, missing or unclear in the manual

- **Building constants (isa.md §3 SET, §2.5).** `set` only reaches 0-31, and
  no instruction loads a wider immediate. I built thresholds with
  `mov y, y + y` doublings and the CRC preset and residue with `~` and `::`.
  It works, but the manual never says how to get a 16-bit constant into a
  register. Pulling it from the TX FIFO is the other option.
- **TIMEOUT counting (§2.2).** "Trap on evaluation TIMEOUT + 1" counts
  evaluations, which means ticks, not clocks. At CLKDIV 49 one evaluation
  is 50 clocks. I read it that way, and the measured EOF behaviour agrees.
- **Trap address and ORIGIN (§2.2 / "Program memory and pages").** The
  manual calls TRAP "a full 9-bit PC", and it is unclear whether that is
  relative to ORIGIN. I avoided the question by loading at origin 0.
- **CRC_IN (§2.3).** The manual says "every completed `IN src, 1`" feeds
  its bit. I relied on this being only n = 1, and I feed the bits only
  through `in y, 1`.
- **Bench cycle counter (host API).** `bench.cycles` is not part of the
  documented bench API (hostapi.py's docstring). The host uses it where it
  exists and otherwise counts its own `run()` clocks. That count
  under-counts on a slow port, which only makes the host wait longer, well
  inside the 2,000,000-clock grace period.
- **Decisions I was unsure about.**
  - Frames with a bad CRC, or with fewer than 5 bytes, are dropped rather
    than returned.
  - A partial last byte is not detected separately. The CRC check almost
    always catches it.
