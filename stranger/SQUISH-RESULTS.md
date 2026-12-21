# SQUISH round: results

Judged 20 Dec 2026 under [SQUISH-PREREG.md](SQUISH-PREREG.md). Deviations are
in [SQUISH-DEVIATIONS.md](SQUISH-DEVIATIONS.md). Published on 21 Dec 2026 with the owner's go.
Four raw Codex session logs, which hold encrypted reasoning, stay private;
the readable GPT transcripts are here, as in earlier rounds.

**All four hand-ins pass: send 2 of 2, receive 2 of 2**, on the model and on
the RTL in lockstep, and on the signed-off gate-level netlist at all three
corners (12 of 12 runs). No host help, no breach, no void, no run with no valid
test. Every control was rejected.

Disclosure: the owner knows the chip, so the protocol could unconsciously
suit it. Its data sets its timing, so the chip's timing proof does not cover
it, by design.

## Grades

| hand-in | direction | vendor | model | RTL (lockstep) | review | grade |
|---|---|---|---|---|---|---|
| squish-tx-claude | send | Claude (claude-opus-5-5) | PASS | PASS, 167,981 clocks, 300 reads equal | no host help | **pass** |
| squish-tx-gpt | send | GPT (gpt-6.3-astra, high) | PASS | PASS, 188,047 clocks, 586 reads equal | no host help | **pass** |
| squish-rx-claude | receive | Claude | PASS (and at all 4 corners) | PASS, 122,718 clocks, 216 reads equal | no host help | **pass** |
| squish-rx-gpt | receive | GPT | PASS (and at all 4 corners) | PASS, 110,698 clocks, 114 reads equal | no host help | **pass** |

Every session ended by itself, well inside the 3 h limit: 5, 3, 12 and 8
minutes. None was resumed.

## How each program works (from its NOTES.md and the reviewer)

- **squish-tx-claude.** One engine, 37 words, CLKDIV 0. The host copies the
  byte count and the bytes into packet RAM and starts DMA into the TX FIFO
  (N + 3 writes, limit N + 4). Each symbol is a flip, a `jmp x--` delay loop of
  5 clocks per pass, and 22 clocks of decision work; all five paths (bit,
  bit after a new byte, snap at 8, snap at 16, close) are padded to the same
  22 clocks, so a symbol is exactly 5p clocks. The bit update is branch-free.
- **squish-tx-gpt.** One engine, 29 instructions, CLKDIV 0, the same
  host pattern (count + bytes by DMA, one acknowledgement read). The pin is
  inverted with a loopback MOV; every path from flip to flip is counted to
  40 + 5Y clocks.
- **squish-rx-claude.** Two programs. Engine 1 runs once in `setup()` (30
  words) and uses the MAC to write a spacing table into packet RAM:
  spacing -> length 8..16, or 0 for an error. Engine 0 (81 instructions plus
  padding, over two pages, with a trap handler for the idle timeout) waits
  for each flip, reads TIME, looks the spacing up in the table and applies
  the bit, snap and wall rules; bytes go MSB first into the ISR, with end
  markers. The host reads the words back and splits them at the markers.
  The table is built by firmware, not the host (the invented round's host
  help was host-built tables).
- **squish-rx-gpt.** Three engines: `symbols.pasm` (81 words) times flips with
  TIME differences, keeps the expected nominal spacing so jitter never
  accumulates, and checks every symbol to +-1 sample; `bytes.pasm` (27) checks
  the bit count and packs bytes; `runt.pasm` (8) flags pulses that are too
  short. The host measures its own bus latency in `setup()` and uses the
  signal length it is given to set one stop time; the reviewer counted this
  as not host help (no wire observation is used).

Both receivers run at every corner (nominal, every symbol 1 clock short, every
symbol 1 clock long, alternating +1/-1) as well as at the judged random timing.

## Record

| step | when (UTC) | commit | result |
|---|---|---|---|
| spec, reference, harness | 20 Dec 22:17 | `b809ffc2` | ref.py SELFTEST OK |
| GPT second decoder | 22:17-22:19 | - | [dec2.py](inv-squish/dec2.py), [NOTES](inv-squish/decoder2-NOTES.md) |
| agreement | 22:20 | - | AGREE: 91 kit cases, 1,000 random messages ([agree.txt](inv-squish/agree.txt)) |
| **seal** (pre-registration, decoders, tasks) | 22:23:58 pushed to `pemu-builds` branch `squish` | `e42a59b9` | [SHA256SUMS-seal](inv-squish/SHA256SUMS-seal) |
| programmers | 22:24-22:42 | `2313d501` | four hand-ins, audits, transcripts |
| review (GPT) | 22:43-22:45 | `131f1bba`, pushed 22:45:32 | [review.md](inv-squish/results/review.md): 0 host help, 0 breaches |
| seed | 23:30:00 | - | drand quicknet round 35002012, `ac665759...94db5fb2` ([beacon-seed.txt](inv-squish/beacon-seed.txt)) |
| model verdicts, controls | 23:30-23:31 | this commit | [model-verdicts.txt](inv-squish/results/model-verdicts.txt), [controls.txt](inv-squish/results/controls.txt) |
| RTL in lockstep (Verilator 5.052, local Mac) | 23:31-23:32 | this commit | **4 of 4 PASS**, model and RTL equal on every clock; [rtl/TABLE.md](inv-squish/results/rtl/TABLE.md); src/ and model.py equal `05ab6850` ([lock.txt](inv-squish/results/rtl/lock.txt)) |
| gate level (signed-off netlist, gds run 48342849016, cell delays at typ, slow, fast; Icarus, `test/wire_gl.py`) | 23:33-00:11 | this commit | **12 of 12 runs pass, 4 of 4 hand-ins at every corner**, 1,768,356 clocks compared with the model; [gl/TABLE.md](inv-squish/results/gl/TABLE.md) |

## Controls

| control | rejected |
|---|---|
| ref.py's broken signals at the judged seed (LSB first, no final snap, 120 ns unit, every symbol 2 clocks long, inverted bits, 4 us gap, no reference, no closing flip) | 8 of 8, by both decoders |
| damaged copies of each passing send capture (2 each of drop, stretch, extra pulse, cut; 2 symbols +2 clocks, 2 symbols -2 clocks) | 24 of 24 |
| each send capture against another seed's messages | 2 of 2 |
| each receive hand-in's returned list against another seed's messages | 2 of 2 |

Outside the controls, as pre-registered: one symbol of each send capture
moved by 1 clock either way (inside the +-20 ns tolerance) was **accepted**,
4 of 4, as the spec says it must be. A timing error shows up only once it
leaves the tolerance; at 2 clocks every one was caught.

## Predictions

| quantity | prediction (range) | result | |
|---|---|---|---|
| send passes (of 2) | 2 (1 to 2) | 2 | held |
| receive passes (of 2) | 1 (0 to 2) | 2 | in range, above the prediction |
| controls rejected | all | all (36 of 36) | held |
| RTL against the model | identical in every run | identical in 4 of 4 | held |

The receive prediction was cautious: the invented round's only misses were
host help on receive. Here both receivers did the whole job in firmware.

## What this does and does not show

- Fresh agents from two vendors, with only the manual and tools, programmed a
  protocol a person invented after the freeze, in both directions, first try.
- One protocol and four hand-ins: a case, not a rate.
- Simulation only: model, RTL and gates (cell delays only, no wire delays); no board.
- The organiser (Claude) wrote SPEC.md from the owner's text, the reference,
  the harness and the controls. The second decoder is GPT's, from SPEC.md alone.
- GPT sessions' reads were audited, not blocked (no Docker on this Mac); the
  audits and the reviewer found nothing outside the sessions' folders.
- Spec clarification 5 (a message that ends on a wall closes with a snap) is
  the organiser's literal reading of rule 5; the owner should confirm it.
