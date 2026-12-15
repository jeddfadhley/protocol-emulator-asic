# Chronium v5 stage designs (stages 2–7), 5 Dec 2026

Build-ready designs for parallel branches. Read with `docs/v5-plan.md` and `docs/isa.md`.
Numbers marked *est.* are estimates, not measurements. Rival designs were not consulted.

## 0. Preconditions and decisions that differ from the plan

1. **Stage 1b comes first, serially, before any branch** (about 1.5 days). The v5 tree today
   still has a 6-bit PC and 128-word DMA registers. Stage 1b delivers the rest of the plan's
   stage 1 (`page`/`ljmp`, 9-bit PC, TRAP/WRAP high bits, `RAM_ADDR[9:0]`, `DMAn_ADDR/COUNT`,
   `PCn`) plus the scaffold below. Every later stage plugs into it; without it, stages 3–5 all
   edit the same lines.
2. **Scaffold (in 1b):** `BANK` (0x78), `FEATURES` (0x7D), an `ext` input on `pe_engine` (with
   `ext` = 1 the engine ignores every offset: no register write, no FIFO side effect, reads 0),
   the packet-RAM arbiter in `pe_core` written as one priority list, the pin/flag merge written
   as functions, `formal/ni_pad.v` (two-copy miter at `tt_um_*`), and comment anchors
   `// HOOK:S2` … `// HOOK:S5` where each stage inserts code.
3. **No TX line-coding hardware** (stage 5). Receive is where hardware unlocks protocols;
   transmit is already exact from pre-encoded symbols in the 1,024-word RAM. Section 5.
4. **Recogniser stores a 128-run window** in RAM instead of computing purely per edge. The
   reference extractor is five passes over the runs; a one-pass version would not be bit-exact
   with the trained net. Section 3.5. Needs a 1-hour check on VAL first.
5. **Stages 6 and 7 probably exclude each other** on area. Section 6.

## 1. One plan for encodings and addresses

### Free encodings (every v4 binary stays valid: the v4 assembler emits none of these)

| Encoding | v4 behaviour | Used by |
|---|---|---|
| SET dst 7 | NOP | 1b: `page n` |
| MOV dst 3 (CRC), op 3 | plain move | S2: `mov crc, crc swap` |
| op 100 (PUSH/PULL) with bit 4 = 1 | bits [4:0] ignored, always 0 | S3: `mput` / `mget` |
| op 100 with bit 4 = 0, [3:0] ≠ 0 | ignored | reserved |
| MOV op 3, dst 4–7; OUT dst 7; SET FLAG imm[3] | plain move / NULL / ignored | reserved |
| SHIFT [15:14] | stored as 0 | S2: `CRC32`, `CRC_FCS` |

`test_spec_clarifications.py` point 14 changes for `mov crc` op 3 only. CI adds a scan: no
shipped `.pasm` binary contains a newly used encoding.

### Global registers (0x60–0x7F)

| Addr | Name | Stage | Fields |
|---|---|---|---|
| 0x60 | CTRL | S4 adds | [10] RESTART2, [11] RESTART3 (pulses, so one write restarts all engines together) |
| 0x70 | IMEM_SEL | S4/S6 | [2] engine 2, [3] engine 3. Reset stays 3 |
| 0x72–0x75 | DMAn_ADDR, DMAn_COUNT | 1b | with `BANK.ENG` = 1: channels 2, 3 |
| 0x76, 0x77 | PC0, PC1 | 1b | with `BANK.ENG` = 1: PC2, PC3 |
| 0x78 | BANK | 1b | [0] ENG: blocks 0x40/0x50 address engines 2/3. [1] EXT: block offsets address the extension registers. Reset 0 |
| 0x79 | CTRL2 | S4 | CTRL's layout for engines 2/3: [0] EN2, [1] EN3, [4][5] RESTART, [6][7] STEP, [8][9] FLUSH |
| 0x7A | MAC_CTRL | S3 | [1:0] OWNER engine, [2] EN, [15] BUSY (read only) |
| 0x7B, 0x7C | MAC_ACC0, MAC_ACC1 | S3 | read only: accumulator [15:0], [31:16] |
| 0x7D | FEATURES | 1b | read only: [0] CRC32, [1] MAC, [2] LINE, [5:3] engines, [7:6] RAM (0 = 1,024 words, 1 = 2,048) |
| 0x7E, 0x7F | – | – | reserved, read 0 |

Legacy 0x6A/0x6B exist for channels 0/1 only. `VERSION` stays 5; host software reads `FEATURES`,
so whichever stage ships last is discoverable.

### Extension registers (engine block offsets with `BANK.EXT` = 1)

| Off | Name | Stage | Lives in |
|---|---|---|---|
| 0x0 | LINECFG | S5 | pe_line |
| 0x1 | BITINC | S5 | pe_line |
| 0x2 | LINEPH | S5 | pe_line |
| 0x3 | LINESTAT | S5 | pe_line |
| 0x7 | CRCPOLY_X | S2 | pe_engine |
| 0x8 | CRC_X | S2 | pe_engine |

Other offsets read 0. `pe_core` routes offsets 0–3 to `pe_line`; `pe_engine` answers 7 and 8.

## 2. Stage 2: CRC-32 and the sticky-bit race

**CRC.** The register becomes 32 bits: `V` (visible: source `crc`, MOV destination, register
0x8) on top and `H` (hidden: `CRC_X`) below. Polynomial `{CRCPOLY, CRCPOLY_X}`. Per bit b:

```
fb = V[15] ^ b
V  = {V[14:0], CRC32 ? H[15] : 0} ^ (fb ? CRCPOLY : 0)
H  = CRC32 ? ({H[14:0], 0} ^ (fb ? CRCPOLY_X : 0)) : H
```

With `SHIFT.CRC32` (bit 14) = 0 this is v4's unit exactly. The feedback tap is the same in
both modes, so the executor path gains one AND gate. Any width up to 32 works left-justified
(CRC-17/21/24 too).

- `mov crc, crc swap` (MOV dst 3, op 3; source field ignored, assembler emits 4) exchanges V and H.
- `SHIFT.CRC_FCS` (bit 15): source `crc` reads as `bitrev16(~V)`. Host reads are unaffected.

**Ethernet FCS bit order.** Ethernet sends each byte LSB first. Feeding bits in wire order
into this MSB-first register with polynomial 0x04C11DB7 (`CRCPOLY` = 0x04C1, `CRCPOLY_X` =
0x1DB7) and both halves preset to 0xFFFF is the standard reflected CRC-32. The FCS is the
complement of the register, sent bit 31 first. With `OUT_RIGHT` (as `eth_tx` shifts) and
`CRC_FCS`: `mov osr, crc`, 16 bits out, `mov crc, crc swap`, `mov osr, crc`, 16 bits out.
Receive: after the FCS has passed through, `{V, H}` = 0xC704DD7B.

**Race fix.** The executor exports event pulses; the flop becomes
`timed_out <= (timed_out & ~clear) | ev_timed_out`, and the same for `rx_ovf`. A write-1 clear
in the clock an engine raises the bit now leaves it set. `tx_ovf` has no race (both come from
the host). The FLAGS order (host last) is unchanged. Clarification 11 and `test_11` flip.

- **Files:** `pe_engine.v` only (CRC lines, STATUS lines, ext offsets 7/8). Model `Engine`;
  `asm.py` (`swap`); `isa.md` 2.3 and point 11.
- **Tests:** model against `zlib.crc32` on random frames (wire bits, residue); all v4 CRC
  programs bit-identical with `CRC32` = 0; lockstep; `eth_rx`/`eth_tx` scenario with the FCS
  on chip; a race test on every clock offset.
- **Formal:** with `CRC32` = 0, V's next value equals v4's `crc_step` and H changes only by
  swap or host write; `$past(ev_timed_out)` implies `timed_out`. Timing miter: H, `CRC_X`,
  `CRCPOLY_X` are free data; the theorems are unchanged.
- **Cost (est.):** 500 cells for two engines, 8,000 µm². Risk low. Open firmware risk: fitting
  the three FCS instructions into `eth_tx`'s 5-clock bit; fallback is FCS check on receive
  only, host-computed FCS on transmit.

## 3. Stage 3: shared multiplier and the recogniser

### 3.1 Module `pe_mac.v` (new)

A 17×17 signed multiplier core (operands sign- or zero-extended from 16 bits), a 40-bit
accumulator, three 10-bit RAM pointers and a small sequencer. Everything is registered:
operand registers → product register → accumulator. No path touches an engine.

Engine side, op 100 with bit 4 = 1:

```
mput r, src    [7]=0  [6:5] src: 0 X, 1 Y, 2 TIME, 3 ISR   [3:0] r
mget dst, q    [7]=1  [6:5] dst: 0 X, 1 Y, 2 ISR (count 16), 3 OSR (count 0)   [3:0] q
```

Both **stall while the unit is busy** (like a blocking PULL) and complete in one tick
otherwise. For an engine that is not `OWNER`, or with `EN` = 0, they complete at once and do
nothing (`mget` gives 0).

| r | mput | Busy clocks (uncontended) |
|---|---|---|
| 0, 1, 2 | PA, PB, PW ← data[9:0] | 0 |
| 3 | CFG: [4:0] S, [5] A8 (stream A words hold two signed bytes, low first), [6] B8 (two unsigned bytes), [7] CLAMP8, [8] UA, [9] UB (unsigned operands) | 0 |
| 4 | BIAS: acc ← sign-extended {RAM[PA+1], RAM[PA]}, PA += 2. data[0] = 1: acc ← 0 instead | 3 (or 1) |
| 5 | RUN n = data[9:0]: n times acc += A × B, A and B from streams PA and PB | 2n + 3 |
| 6 | WR: RAM[PW] ← data, PW += 1 | 2 |
| 7 | INC: RAM[data] += 1, saturating | 3 |
| 8 | RD: RDQ ← RAM[data] | 2 |
| 9 | MULA: A ← data | 0 |
| 10, 11 | MUL / MACC: acc ← (or +=) A × data | 2 |
| 12 | LOG: LGQ ← 8·msb(data) + the 3 bits below the MSB (`lg8`; `lg4` = LGQ >> 1) | 1 |

| q | mget |
|---|---|
| 0 | RES: `acc >> S`, low 16 bits; with CLAMP8 clamped to 0..255 |
| 1, 2, 3 | acc[15:0], acc[31:16], acc[39:32] sign-extended |
| 4, 5 | RDQ, LGQ |

**Fixed latency.** A RUN term is always two RAM grants (slot A, slot B), even when packing
makes a read redundant, then a 3-clock tail. The sequencer's state depends only on the
command, `n`, CFG and the grant sequence, never on an operand, a RAM word or the accumulator.

**Arbitration.** Engines: none at run time. `MAC_CTRL.OWNER` is static; other engines' ops are
no-ops. Two engines that must share hand over through the host or an event flag. This removes
any timing channel between engines. RAM port: host > DMA0 > DMA1 (> DMA2 > DMA3) > MAC. The
MAC is last, so no DMA grant ever depends on it; contention only stretches the MAC's busy time.

### 3.2 Hooks

- `pe_engine.v`: one new branch in the op-4 case; ports `cop_we`, `cop_idx[3:0]`,
  `cop_src[1:0]`/`cop_wdata[15:0]`, `cop_ready` (in), `cop_q[15:0]` (in). `done = cop_ready`.
- `pe_core.v`: instance; owner mux; one arbiter line; `bus_rdata` for 0x7A–0x7C.
- **Timing:** `cop_ready` is a registered busy bit and a static compare (two gates into
  `done`, like `rx_full`). `cop_q` is a 6:1 mux of flops into the final X/Y mux. `cop_wdata` is
  a 4:1 mux of engine registers into `pe_mac` flops.

### 3.3 Model, assembler, tests, proofs

- Model: class `Mac` clocked from `Core.clock` with the same grant order; `Engine.execute`
  gets the op-4 branch. Assembler: `mput`/`mget` with named registers (`mac.pa`, `mac.run`, …).
- Tests: lockstep with random commands under random host/DMA contention; `IntMLP.logits`
  bit-exact from RAM on 1,000 feature vectors; every v4 scenario with `EN` = 0.
- Formal, `pe_mac` alone: two copies with the same commands, `n`, CFG and grants, and free
  operands/RAM data/accumulator, have identical `busy` and RAM request traces (constant time).
  One RAM access per clock; pointers advance exactly as specified.
- `pe_core`: `mac_gnt == mac_req && !host && !dma`; `pe_dma` has no MAC input (structural).
- `ni_timing.v`: `mput`/`mget` count as decisions in theorem 1 and are excluded in theorem 2,
  like blocking PULL. `ni_pad.v`: MAC state free in both copies, `MAC_CTRL` equal.
- **Cost (est.):** 3,300 cells, 45,000 µm². Risk: medium (multiplier timing is one full cycle
  between flops; if it misses, add a second product register and one clock to every latency).

### 3.4 Recogniser firmware (one engine, about 300 instructions, uses pages)

RAM map (1,024 words; a dedicated mode, the host loads the model):

| Words | Content |
|---|---|
| 0x000–0x30F | model: per neuron `bias_lo, bias_hi`, then int8 weights packed two per word, row padded (16 × 44 + 7 × 10 = 774 words), then shifts and thresholds |
| 0x310–0x362 | 83 counters, normalised in place into the 83 features, in net input order |
| 0x363–0x372 | hidden layer (pass-1 octave counters before that) |
| 0x373–0x379 | logits, then votes |
| 0x37A–0x37E | scratch |
| 0x37F–0x3FF | 129 edge time-stamps, differenced in place into 128 runs |

1. **Capture:** `wait any edge 0` / `mput mac.wr, time` / `jmp y-- loop`: three ticks per edge,
   edges at least 4 ticks apart (`record.pasm` needs 6). A `timeout` trap abandons a window
   that is too slow.
2. **Features:** the five passes of `features.extract` over the stored runs, with `LOG` for
   `lg4`/`lg8`, `INC` for histograms, `MULA`/`MUL` for `r × Q`. N = 128 gives R = 512 exactly, so
   normalisation is a shift. U and Q by shift-subtract in firmware. About 1 ms *est.*
3. **Inference:** per neuron `BIAS`, `mput mac.pb`, `RUN 83` (or 16), `mget x, res`, `WR`.
   About 3,100 clocks (62 µs).
4. **Vote:** up to 5 windows; a window answers when its margin ≥ t (16); majority of answers. *(Changed 6 Dec to round 7's L1 rule: all answering windows agree, at least 2; ROUND7.md.)*
   The result word goes to the RX FIFO and event flag 7 is set. The host loads the decoder the
   class names; the decoder's own CRC/parity confirms, as the plan says.

**Before writing firmware:** run VAL with windows cut to 128 runs (feature 31 becomes
constant). If accuracy drops, retrain on 128-run windows; do not touch FRESH-TEST.

## 4. Stage 4: third engine

- **Memory:** `u_imem2`, a 512x16 at x = 416.64, y = 40, FS (stripe slot k = 6); two
  `PDN_MACRO_CONNECTIONS` lines.
- **Registers:** `BANK.ENG` = 1 puts engine 2 at 0x40. `CTRL2`, `IMEM_SEL[2]`, `freeze[2]`,
  channel 2 at 0x72/0x73, PC2 at 0x76.
- **Order:** pins and flags apply engine 0, 1, 2, (3), then the host; the later writer wins.
  Build the merge as a balanced tree (two mux levels for four engines), not a chain.
- **DMA:** `pe_dma` gets a channel-count parameter; priority 0 > 1 > 2; `sel` two bits.
- **Files:** `pe_core.v`, `pe_dma.v`, `config.json`, tests' register helpers. `pe_engine.v`
  untouched.
- **Model/asm:** `Core` takes an engine count; the assembler is unchanged.
- **Proofs:** `ni_timing.v` is per engine and carries over unchanged, which is the per-engine
  timing proof. `pe_core`: fetch-address and freeze properties instantiated for engine 2.
  `pe_dma`: re-prove for three channels. `ni_pad.v`: IMEM2 equal, FIFOs/RAM/pins free.
- **Cost (est.):** 4,900 cells (66,000 µm²) + 45,300 µm² macro. Risk medium: routing around
  four macros on the bottom edge.

## 5. Stage 5: line decoding and clock recovery (`pe_line.v`, one per engine)

**No ISA change and no `pe_engine` change.** With `LINECFG.EN`, that engine's view of input
pins 12–14 (the host SPI lines, useless to engines) is replaced by:

| Pin | Signal |
|---|---|
| 12 | RX_BIT: the decoded, destuffed data bit, held |
| 13 | RX_CLK: toggles once per delivered bit |
| 14 | RX_EVT: stuff error, code violation or SE0; high until the next delivered bit |

Firmware: `IN_BASE` = 12, `JMP_PIN` = 14, loop `wake pin` / `wait any edge 1` / `in pins, 1`.
Two instructions per bit with `CRC_IN` and autopush to DMA; `jmp pin` handles the event.

**Clock recovery:** a 16-bit phase accumulator adds `BITINC` every clock (bit rate = clk ×
BITINC / 65536). An edge on `RX_PIN` re-synchronises it: to 0 for NRZ/NRZI/biphase (bit
boundary), to 0x8000 for Manchester when the edge falls in the mid-bit window. The sample target is
`LINEPH.SAMPLE` × 256. Manchester delivery follows the window and ordering rules in
[ISA §2.6](isa.md#26-receive-line-decoding).

| Register | Fields |
|---|---|
| LINECFG | [3:0] RX_PIN, [4] EN, [6:5] CODE: 0 NRZ, 1 NRZI, 2 Manchester, 3 biphase-mark; [7] INV; [10:8] STUFF n (0 = off); [11] ONES (count ones only: USB, HDLC; else either level: CAN); [12] SE0 (watch RX_PIN + 1); [13] SYNC_FALL (CAN hard sync) |
| BITINC | phase increment |
| LINEPH | [7:0] SAMPLE, in 1/256 bit |
| LINESTAT | [0] STUFF_ERR, [1] CODE_VIOL, [2] SE0 (write 1 to clear), [3] LOCKED |

**What it unlocks, concretely:**

| Protocol | Today | With stage 5 |
|---|---|---|
| USB full speed receive | does not fit: re-timing needs 4 instructions in a 4.17-clock bit | should fit: BITINC 15729, SAMPLE 0x60, NRZI, STUFF 6 ONES, SE0. 2 clocks of firmware per bit, CRC-16 on chip, a 1,023-byte packet fits the RAM. Transmit stays out at 50 MHz (jitter); at a 48 MHz clock it is 1 instruction per bit from pre-encoded symbols, untested |
| 10BASE-T receive | about 5 clocks of firmware per 5-clock bit, nothing spare | 2 instructions per bit; with stage 2 the FCS is checked on chip, full-size frames |
| CAN | `can_rx` fills 64 of 64 words; host does stuffing | hardware sync, sample point and destuffing; receiver about 25 words *est.*, so receive + ACK + filter fit one engine. End of frame arrives as RX_EVT |
| HDLC, USB-PD/S-PDIF (biphase), RC5, DALI | firmware loops | same loop, different LINECFG |

Not unlocked: Manchester at 20 Mbit/s, 100BASE-TX (clock ratio), USB device replies at 50 MHz.

- **Files:** new `pe_line.v`; `pe_core.v` (instances, 3-bit pin overlay per engine, ext
  read mux). Model: class `Line`; assembler unchanged.
- **Timing:** one 2:1 mux on three `pin_in` bits per engine. If slack suffers, fold it into a
  private copy of the second synchroniser flop.
- **Tests:** decoders against jittered generators (±1 clock, ±1% rate); USB FS packets from a
  capture; lockstep. **Formal:** RX_CLK toggles at most once per sample; phase update
  independent of everything but pin and config. `ni_timing.v` unchanged (pins are already
  free); `ni_pad.v`: `pe_line` state free, it drives no pad.
- **Cost (est.):** 420 cells per engine. Risk low for RTL, medium for the USB claim until a
  real device is decoded on the FPGA.

## 6. Stages 6 and 7

**Area ladder** (*est.*; placed cells = synthesised × 1.33 as in v4; core 1.21 mm²):

| After | Placed cells + macros | Utilisation |
|---|---|---|
| Stage 1 | 378,000 µm² | 31% |
| Stages 2–5 | 604,000 µm² | 50% |
| + Stage 6 | 737,000 µm² | 61% |
| + Stage 7 as well | 820,000 µm² | 68% (over the 65% ceiling) |

**Stage 6 (fourth engine).** Engine 3 at 0x50 with `BANK.ENG` = 1, `CTRL2[1]`, `IMEM_SEL[3]`,
channel 3, `u_imem3` at x = 1091.04 (k = 16) with a placement blockage in the 33 µm gap to
`u_imem1`. Same files as stage 4. **Go** only if, after stage 5 merges: utilisation ≤ 52%,
typical slack ≥ +1.5 ns, slow corner ≥ 47 MHz, CI layout ≤ 3.5 h, detailed routing converges
with zero violations, no slew/cap/antenna violations on macro pins.

**Stage 7 (larger packet RAM).** A second 1024x16 (the proven macro) on the top edge, pins
facing down; address bit 10 selects the macro, with a registered select on the output mux.
`RAM_ADDR`, `DMAn_ADDR` and the MAC pointers grow to 11 bits; `COUNT` keeps 0x7FF = forever.
It buys full-size frames in both directions at once and a 256-run recogniser window. Larger
instruction memories buy nothing (no program is near 512 words). **Go** only if utilisation
before it ≤ 56%, same slack limits, CI layout ≤ 4 h. Expect to build 6 or 7, not both; if both
pass their gates on paper, build 6 (the ladder's order).

## 7. Parallel work plan

After stage 1 is green, one agent does **stage 1b** (section 0). Then three branches off it:

| Branch | Owns | Files it may edit |
|---|---|---|
| A `v5-s2-s5` | stage 2, then stage 5 | `pe_engine.v` (CRC, STATUS, ext 7/8), new `pe_line.v`, `pe_core.v` at `HOOK:S5` only |
| B `v5-s4` | stage 4 | `pe_core.v` (engines, merge tree, registers), `pe_dma.v`, `config.json` |
| C `v5-s3` | stage 3 and the recogniser firmware | new `pe_mac.v`, `pe_engine.v` op-4 branch and ports, `pe_core.v` at `HOOK:S3` only, `sw/pemu/nn/` |

Model and assembler: each branch adds its own class or branch (`Mac`, `Line`, CRC lines,
engine count); nobody reorders existing code.

**Merge order:** 2 → 4 → 3 → 5 → 6 → 7. Stage 2 is smallest and proves the process. Stage 4
goes before 3 and 5 because it changes the structure they plug into (owner mux and `pe_line`
are then instantiated for three engines once). Gate A needs 1–4; stage 5 is the one to drop.

**Checklist per merge:**
1. Rebase on `v5`; every engine instance has the new ports; `FEATURES` bit set.
2. Yosys structural check, both build variants.
3. Model tests, then RTL lockstep against the model, then cosim scenarios; every v4 program
   binary-identical; the free-encoding scan.
4. `formal/run.sh`, `ni_run.sh`, `ni_sanity.sh` (all vacuity mutations still caught, plus one
   new mutation per stage), `ni_pad.v`.
5. Quick layout (gds-quick): utilisation, typical slack ≥ +1.0 ns, slow ≥ 45 MHz, macro pin
   slew/cap, route time. Record the numbers in `docs/verification.md`.
6. Update `isa.md`; tag `v5-sN-green`. If any step fails and is not fixed in a day, ship the
   previous tag.
