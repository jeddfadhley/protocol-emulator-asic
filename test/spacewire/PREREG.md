# Pre-registration: SpaceWire (Data-Strobe) transmit and receive

Written 2026-12-18 before any counted run. Results go in `RESULTS.md` next to
this file; nothing here is edited after the counted runs start (a deviation
is reported in RESULTS.md, not fixed here). Simulation only: Python model
(`sw/pemu/model.py`) and RTL (`src/*.v`, Icarus via cocotb, the full chip
`test/tb.v` loaded over the SPI host port). No RTL change. No board run.
A time-boxed try, not a SpaceWire link interface.

Before this file was written, three things were run that are not counted:
the codec self-test (`python3 test/spacewire/spw_ref.py`), the assembler's
timing report for both programs (`python3 -m pemu.asm --timing`), and a
harness smoke run on the model (`spw_model.py smoke`: TX at 2 Mb/s, RX at
2 Mb/s and the loopback at 10 Mb/s, 8 data characters each; all passed).

## Standard used

ECSS-E-ST-50-12C, 31 July 2008 (the ECSS .doc of that date):

- 6.3.1 Data-strobe: D follows the bit stream; S changes state whenever D
  does not change from one bit to the next. So exactly one wire changes per
  bit.
- 6.6.1 minimum rate 2 Mb/s; 6.6.5 initial operating rate (10 ± 1) Mb/s.
- 7.2 data character: parity, flag 0, 8 data bits LSB first. 7.3 control
  character: parity, flag 1, 2-bit code (Figure 7-2: FCT 00, EOP 01, EEP 10,
  ESC 11 in sending order); NULL = ESC + FCT; Time-Code = ESC + data char.
- 7.4 odd parity over the previous character's data/control bits, the
  current parity bit and the current flag.
- 7.5 after reset D = S = 0; the first bit is a parity bit of 0, so the
  first transition is on S.

The reference encoder/decoder, `test/spacewire/spw_ref.py`, is written from
these clauses and is what every check compares the chip with.

## What the chip does and what the host does

- **TX** (`sw/programs/added/spw_tx.pasm`, 1 word: `out pins, 2` in the wrap).
  Host: builds characters, parity, NULLs and Time-Codes (7.2-7.5), DS-encodes
  them (6.3.1) into (D, S) level pairs and packs 8 pairs a 16-bit word; feeds
  the words by TX DMA from the packet RAM. Chip: shifts one level pair onto
  pins 8 (D) and 9 (S) every tick: a bit is CLKDIV + 1 clocks, both wires
  written on the same clock edge.
- **RX** (`sw/programs/added/spw_rx.pasm`, 24 words, CLKDIV 0). Chip: tracks
  the (D, S) state, waits for either wire to change (quadrature pattern:
  `wake` on S, `wait` on D), records the new D level as the bit, 16 bits a
  word, RX DMA to the packet RAM. Host: unpacks bits, finds character
  boundaries from link start, checks parity, decodes characters. Not done
  by anyone here: the exchange level (clause 8: handshake, credit, FCT flow
  control, disconnect timeout, error recovery).
- Prediction from the timing report (not a criterion): RX takes 4 ticks a
  bit and 5 for S falling from (0, 1), so all-zero data averages 4.5 clocks
  a bit; the receiver should keep up at 5 clocks a bit (10 Mb/s) and lose
  bits at 4.

## Stimuli

- Characters (`stim.chars(n, seed)`): 4 NULLs (link start), FCT, n data
  characters (00 FF 55 AA plus random bytes, shuffled; seed fixed per case),
  EOP, a Time-Code, the rest, EEP, 2 NULLs.
- RX source (`stim.DSSource`): bit k changes the wires at
  t0 + k·T + u_k clocks; t0 random in [10, 10 + T); u_k uniform in [−J, J]
  (J = 0 or 1 clock, 20 ns); the wires at clock n show every change with
  time ≤ n (edges land on the 50 MHz clock, so a fractional T gives
  1-clock jitter by itself). D on pin 9 (`ui_in[1]`), S on pin 10.
- Loopback: engine 0 runs `spw_tx` (CLKDIV 4, 10 Mb/s) on pins 8-9 and engine
  1 runs `spw_rx` reading pins 8-9 with `CTRL.LOOPBACK`.

## Cases and pass criteria

**M-TX (model).** CLKDIV 0, 4, 24 (50, 10, 2 Mb/s), 512 data characters each
(plus the control characters above), from the packet RAM by TX DMA. Pass,
each case: the characters decoded from the recorded wires by `spw_ref`
equal the sent ones, no parity error, no leftover bits; no step changes
both wires; every interval between consecutive wire changes is exactly
CLKDIV + 1 clocks; the first change is on S.

**R-TX (RTL, lockstep).** The same at CLKDIV 0, 4, 24 with 64, 64, 16 data
characters. Pass: as M-TX, and the model in lockstep
(`StrangerBench(lockstep=True)`) matches the RTL's pins on every clock and
every host read.

**M-RX (model).** T = 4, 4.5, 5, 5.5, 6, 7, 8, 10, 25 clocks a bit, plus
T = 50/11 and 50/9 (11 and 9 Mb/s, 10 Mb/s ± 10 %, clause 6.6.5); J = 0
and 1; seeds 1-4; 200 data characters each (88 cases). Pass, each case: the
received bits equal the sent bits bit for bit, and every whole 16-bit word
arrived (the last partial word is not pushed and not counted).

**R-RX (RTL, lockstep).** (T, J, data characters) = (5, 0, 64), (5, 1, 64),
(4.5, 0, 64), (50/11, 0, 64), (50/9, 0, 64), (25, 0, 16); seed 1. If the
claimed rate below is not in this list, it is run too. Pass: as M-RX, and
lockstep match on every clock.

**M-LOOP / R-LOOP.** 512 data characters on the model, 64 on the RTL
(lockstep). Pass: as M-RX.

**Claimed RX rate.** The smallest T in the M-RX list (J = 0 and J = 1 counted
separately) such that every model case at that T and at every larger T in
the list passes, and its RTL case passes. The 9-11 Mb/s cases are reported
against clause 6.6.5 on their own.

**T1. Timing tool**: `python3 -m pemu.asm --timing` on both, reported as is.

## Limits of this check

- Simulation at 50 MHz with edges on clock boundaries. Real D/S skew below
  a clock, pad delays and LVDS are outside it; the chip has no LVDS pads,
  so a real link needs external LVDS drivers and receivers.
- The burst length is the packet RAM (1,024 words: 8,192 bits TX, 16,384
  bits RX). Sustained rates are set by the SPI host port (SCK ≤ clk/8,
  128 clocks a streamed word): about 3.1 Mb/s TX (8 bits a word) and 6.25
  Mb/s RX (16 bits a word) if the host streams continuously. That is
  analysis, not tested here.
- No exchange level, so this is not a SpaceWire link: no handshake, flow
  control, disconnect detection or error recovery on chip.
