# Results: SpaceWire (Data-Strobe) transmit and receive

Run 2026-12-18 against `PREREG.md` (committed before the counted runs, in
cd05b02e). Simulation only; no RTL change; no board. Raw data in `results/`.

## Summary

| | Program | Words | Rate | Proof level |
|---|---|---|---|---|
| TX | `sw/programs/added/spw_tx.pasm` | 1 | 50 Mb/s (CLKDIV 0), 10 Mb/s (CLKDIV 4), 2 Mb/s (CLKDIV 24): a bit is exactly CLKDIV + 1 clocks | model (512 data chars a rate) and RTL lockstep (64/64/16) |
| RX | `sw/programs/added/spw_rx.pasm` | 24 | claimed 11.1 Mb/s (4.5 clocks a bit) by the pre-registered rule; 10 Mb/s with ±1-clock edge jitter and 0.5 clock a bit of margin | model (88 cases) and RTL lockstep |
| Chip to itself | TX on engine 0, RX on engine 1, LOOPBACK | 1 + 24 | 10 Mb/s | model (512) and RTL lockstep (64) |

Every pre-registered criterion was met. The T = 4 clocks a bit (12.5 Mb/s)
RX cases fail, as predicted.

## Who does what

- **Host:** builds the characters (parity, flag, data LSB first, control
  codes, NULL = ESC + FCT, Time-Codes; ECSS-E-ST-50-12C 7.2-7.5), DS-encodes
  them into (D, S) level pairs (6.3.1), packs 8 pairs a word, and starts a TX
  DMA from the packet RAM. On receive it unpacks the bits, finds character
  boundaries from link start, checks parity and decodes. The exchange level
  (clause 8: NULL/FCT handshake, credit, disconnect timeout, error recovery)
  is not done by anyone here.
- **Chip, TX:** shifts one level pair onto pins 8 and 9 every tick. Both
  wires are written on the same clock edge, and the host encoding changes
  only one of them per bit.
- **Chip, RX:** follows the (D, S) state and records one bit per wire change:
  each state waits for D and is woken by S (the `quadrature.pasm` pattern),
  then `jmp pin` on S picks the next state. It sends 16 bits a word to the
  packet RAM by RX DMA.

The earlier "about 5 clocks a bit" estimate was conservative for TX. With
the levels pre-encoded, one `out pins, 2` a tick needs no other instruction,
and the TX DMA refills the FIFO (8 bits a word) much faster than it drains,
so the bit is CLKDIV + 1 clocks with no gaps. 10 Mb/s is CLKDIV 4.

## Checks

**M-TX: pass.** CLKDIV 0, 4, 24, 512 data characters each (5,194 bits, 650
words). In each case the characters decoded by `spw_ref` equal the sent
ones, with 0 parity errors, 0 leftover bits and 0 steps changing both wires.
Every interval between wire changes is exactly 1, 5 or 25 clocks, and the
first change is on S.

**R-TX: pass.** The same at CLKDIV 0, 4, 24 (714, 714, 234 bits), same
results, with the RTL matching the model on every clock (15,983, 18,863 and
13,583 clocks compared).

**M-RX: pass for T ≥ 4.5 clocks; T = 4 fails.** 4 seeds × J ∈ {0, 1} at each T,
200 data characters (2,074 bits) each:

| T (clocks a bit) | Mb/s | J = 0 | J = 1 clock |
|---|---|---|---|
| 4.0 | 12.5 | 0/4 | 0/4 |
| 4.5 | 11.1 | 4/4 | 4/4 |
| 4.545 (10 Mb/s + 10 %) | 11.0 | 4/4 | 4/4 |
| 5.0 | 10.0 | 4/4 | 4/4 |
| 5.5 | 9.09 | 4/4 | 4/4 |
| 5.556 (10 Mb/s − 10 %) | 9.0 | 4/4 | 4/4 |
| 6, 7, 8, 10, 25 | 8.3 to 2.0 | 4/4 each | 4/4 each |

At T = 4 the first wrong bit is bit 19 with J = 0 (all seeds) and bits
11-36 with J = 1. Clause 6.6.5's (10 ± 1) Mb/s initial rate passes at both
ends.

**R-RX: pass.** (T, J) = (5, 0), (5, 1), (4.5, 0), (4.545, 0), (5.556, 0)
with 64 data characters (714 bits, 44 words), and (25, 0) with 16. Every
case is bit-exact with all words present and matches the model on every
clock and every host read (about 17,000-18,000 clocks and 47 reads a case).
Because the claim is T = 4.5 for J = 1 as well, (4.5, 1) was run as the
pre-registration requires, and it passed the same way.

**M-LOOP / R-LOOP: pass.** Engine 0 sends at 10 Mb/s and engine 1 receives it
through LOOPBACK. The model run (512 data characters, 5,194 bits, 324 words)
and the RTL lockstep run (64 data characters, 32,751 clocks compared) are
both bit-exact.

**Claimed RX rate (pre-registered rule): T = 4.5 clocks, 11.1 Mb/s**, for
J = 0 and J = 1.

**T1, timing tool** (`python3 -m pemu.asm --timing`):
- `spw_tx`: "OUT pins (value): tick 0 + 1k", not flagged.
- `spw_rx`: writes no output pins. Every wait re-arms 4 ticks after the
  previous one completes, except after `wait 1 pin 0` at line 27 (state 01),
  where the wait for state 00 re-arms at tick 5. Not flagged.

Both programs were added to `sw/tests/test_asm_timing.py` `ADDED_FLAGGED`
(as not flagged). Its timing-versus-model cross-check passes.

**Lockstep check self-test:** `STRANGER_SELFTEST=3000` on `tx_div4` flips a
model pin at clock 3,000, and the bench reports the mismatch at that clock.
This shows the comparison is live.

## Deviation

The first counted model run (`results/model-run1-loop-harness-bug.json`)
failed M-LOOP: the first wrong bit was 4,097. That was a harness bug, not a
chip result. The loopback case put the RX DMA buffer at word 512, inside the
650 TX words, so received words overwrote TX words before they were sent.
The RX buffer now starts after the TX words (`spw_model.py loop_case`, with
an assertion that both fit). M-LOOP was rerun and passed. The RTL loopback
case ran only after the fix. No criterion was changed. The TX and RX cases
in run 1 match the final run.

## Extra probes (documented, not counted)

`probe.py` (`results/probe.json`) looks below the claim and adds worst-case
data: 200 characters of all 0x00 or all 0xFF.

| T | J = 0 random / 0x00 / 0xFF | J = 1 random / 0x00 / 0xFF |
|---|---|---|
| 4.0 | 0 / 0 / 0 of 4 | 0 / 0 / 0 |
| 4.1 | 0 / 1 / 4 | 0 / 0 / 0 |
| 4.25 | 3 / 4 / 4 | 0 / 0 / 2 |
| 4.4 | 4 / 4 / 4 | 3 / 2 / 4 |
| 4.5 | 4 / 4 / 4 | 4 / 4 / 4 |

The cliff is between 4.4 and 4.5 clocks a bit. The program takes 4 ticks a
bit, or 5 for S falling from (0, 1), so data that alternates those two
states averages 4.5 clocks a bit. **11.1 Mb/s passes, but with no margin.**
10 Mb/s (5 clocks) has 0.5 clock a bit of margin and passed with ±1 clock of
jitter. That is the rate to quote.

## Limits

- Simulation at 50 MHz with edges on clock boundaries. Skew under a clock,
  pad delays and real jitter are not modelled. TX at 50 Mb/s toggles a pad
  at up to 25 MHz, which is not checked at the pads here. The chip has no
  LVDS pads, so a real link needs external LVDS drivers and receivers.
- One burst is at most one packet RAM: 1,024 words, which is 8,192 bits TX
  or 16,384 bits RX. Sustained traffic goes through the SPI host port (SCK
  at most clk/8, 128 clocks a streamed word). By analysis only, not tested,
  that is about 3.1 Mb/s TX (8 bits a word) and 6.25 Mb/s RX (16 bits a
  word).
- If the TX FIFO runs dry, the wires hold their levels, and a far end would
  see a disconnect after 850 ns. The host must keep NULLs flowing.
- The receiver reads the line levels once at start and assumes no change
  while it does so. It has no disconnect detection, and a simultaneous D/S
  change (6.3.2) gives a wrong bit. By inspection (not tested), it does not
  hang: every wait is on levels, so a wrong state ends at once.
- This is not a SpaceWire link interface: there is no exchange level on the
  chip.
