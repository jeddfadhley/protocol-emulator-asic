# DRAFT: outline for the final write-up (to write about 8 January 2027)

*Draft, not linked from the other docs. Proposes the structure of the final
`docs/writeup.md`, written after the v5 go/no-go (22 Dec), the stranger
draw (7 Dec) and the bench sittings. Total about 2,200 words, a little
shorter than today's 2,330, because the judges weight readability.*

## What changes from today's write-up, and why

The competition's main criterion is flexibility, then protocols
demonstrated, anything unique, and how it was built and verified; the
write-up is "weighted heavily", including how easy it is to read. Today's
write-up leads with the promise and puts all hardware evidence near the
end, labelled as limits. The final one should:

1. **Lead with flexibility, shown on real hardware**: the first screen a
   judge sees is a scope photo and a list of protocols, not a theorem.
2. **Then the promise, stated precisely**, with the scope ladder as its
   picture and the proof as its backing.
3. **Then v5** as one section, not scattered: what SRAM, CRC-32, engines
   and the classifier change, and what stayed identical.
4. **Verification and limits stay**, shorter, with every simulation-only
   result labelled where it is stated, not only in the limits list.

If v5 does not ship, section 4 becomes a short "what we tried next" note
(about 150 words) and its budget moves to sections 1 and 3.

## The precise wording of the promise (use everywhere)

> **Data decides whether a pin changes, never when.** The clock tick on
> which each pin changes is fixed by the program and the path it takes.
> Data can change that tick only where the program explicitly branches on
> it, so two runs on different data that take the same branches change
> every pin on exactly the same ticks. This is proven for every program
> and every input, for runs of any length.

Notes for consistency:
- The short form "data cannot move an edge" is fine as a headline, but the
  first use must be followed by the "except where the program branches on
  data" qualifier.
- Constant-time firmware (like `uart_tx`, which never branches on data)
  gets the strong form for free; that is what the scope ladder shows.
- **v5 caveats to state:** a host write into a *running* engine's own
  program memory freezes that engine for one clock (host timing, not data;
  say so). The classifier and shared multiplier, if present, must be shown
  in the proof as unable to affect pin timing (fixed latency, arbitration
  independent of operand values). Only claim the pad-level proof if
  `formal/ni_pad.v` exists and passes on the final design.

## Structure and word budget

| § | Title | Words | Leads with |
|---|---|---|---|
| 0 | Opening: what PEMU is, in five bullets | 250 | Scope ladder photo + one-sentence pitch |
| 1 | Flexible: one design, many protocols | 400 | Protocol table + hardware evidence column |
| 2 | The promise, and why it matters | 250 | The precise wording above + ladder close-up |
| 3 | The design | 300 | Block diagram (v5) + the 7-line UART program |
| 4 | v5: memory, checksums, engines, classifier | 350 | v4 vs v5 table |
| 5 | Measuring other chips: the timing X-ray | 250 | Real-chip X-ray maps (or simulated, labelled) |
| 6 | How we know it works | 250 | Verification table |
| 7 | The chip | 100 | Labelled v5 layout |
| 8 | Limits | 100 | Bullet list |
| 9 | How it was built (AI) and trying it | 100 | Links |
| | **Total** | **2,350 → trim to 2,200** | |

Trim target: § 3 and § 6 can each lose 75 words by pointing to
isa.md and verification.md.

### § 0. Opening (250)

- One sentence: a chip that speaks hardware protocols in firmware.
- **Figure 1: the scope ladder** (`2a_ladder.png`), captioned "Real
  hardware (FPGA)". This replaces the chip-art picture as the first image;
  chip art moves to § 7.
- Five bullets, each with its evidence tag (Real hardware / Proven /
  Simulated): protocols count and how many written after freeze; the
  promise; protocols nobody wrote (remote cloned on real hardware); it
  measures other chips (real USB-serial chips); verification in one line.
- Line for judges: link to the ten-minute tour and the video [VIDEO URL].

### § 1. Flexible (400)

- Blind test (5 after first freeze, CAN receive failure → v4) and the 12
  added with no change: the generalisation story in 100 words.
- **Stranger test results** [STRANGER RESULTS]: drawn by a public beacon,
  written by fresh agents from the manual alone. Report failures too.
- **Protocol table** with an extra column: *Evidence*: Real hardware
  (outside equipment) / FPGA self-test / Simulation + sigrok. This is the
  section's key improvement.
- Beyond protocols: VGA, music, MIDI (one sentence each, FPGA photos).
- Record and replay: TV remote cloned (real), learning IR.
- **Figures:** protocol table; `vga-frame` as a photo of the real monitor.

### § 2. The promise (250)

- The precise wording (above).
- Why it matters in two sentences: trading-system network hardware;
  constant-time crypto; and it is the precondition for the X-ray and the
  9.70 µs trigger.
- What the scope shows (measured bit time, edge spread [2A SPREAD] ns) vs
  what the proof shows (all programs, all inputs, any length). Be explicit
  that the photo illustrates one program and the proof covers all.
- Ethernet trigger: 9.70 µs reply, **simulated** [or real, if 3d + a
  trigger test happened].
- **Figure:** two-panel ladder: 20 µs/div and 2 ns/div.

### § 3. The design (300)

- Engines, `1 + delay` ticks per instruction, half-clock outputs, FIFOs,
  timeouts with trap, CRC, edge waits/timestamps, DMA, differential
  outputs, constant-time `skip`.
- What PIO and PRU lack (keep, one short paragraph).
- The UART program (keep; it is the best single illustration).
- **Figure:** block diagram, redrawn for v5 (SRAM blocks, CRC-32, engine
  count, classifier if present).

### § 4. v5 (350) — only what passed the 22 Dec go/no-go

- **Table: v4 vs v5**: program memory (64 words latch → 512 words SRAM),
  packet RAM (128 words → 1,024; full 1,518-byte frames), CRC (16 → 32
  bits, Ethernet FCS on chip), engines (2 → [3]), classifier ([yes/no]),
  cells, utilisation, timing at typ/slow corner.
- **Compatibility:** every v4 program binary-identical and clock-for-clock
  the same (state how tested: all cosim/scenario tests).
- **Far jumps:** `page` prefix, one visible extra tick, constant time.
- **The classifier** (if it ships): features (interval histogram, edge
  count, duty), 32→16→16 int8 MLP, weights in packet RAM, retrainable,
  about 32 µs. Accuracy simulated [X]% and on held-out real captures [Y]%.
  Wording: "triage"; "we found no prior art" (not "first ever").
- **Shared multiplier** (if it ships): fixed latency, provably no effect on
  pin timing.
- **How SRAM was made to work**: macro power stripes, the fetch trick (the
  SRAM's address register replaces the fetch register, so no extra stage).
  This is a "new technique" the judges asked to have explained clearly.
- **Figure:** v5 layout with macros labelled; classifier confusion matrix.

### § 5. The timing X-ray (250)

- The idea in 3 sentences.
- **Real chips first** [BENCH 2d]: three USB-serial chips, three maps.
  State exactly what was inferred and how confident.
- Simulated calibration: 11,700 cells matched prediction; 120/120 in
  family; 59 "unknown" + 21 misnamed of 80 out of family.
- BERT and "What is this wire?" in one sentence each; link instruments.md.
- **Figure:** real-chip maps (three panels) + one simulated reference map.

### § 6. How we know it works (250)

- Keep the table; add a row "Real hardware (lab)" with the bench results.
- v5 rows: proofs re-run on the SRAM design; pad-level proof (if it
  exists); gate-level at three corners on v5; mutation count on v5.
- Superoptimiser: one sentence.
- Mistakes caught: one sentence + link to ai-usage.md.

### § 7. The chip (100)

- Process, tiles, cells, area, memory, power, timing at both corners.
- Chip art (keep: it is memorable) if it was re-fitted on v5.
- **Figure:** labelled layout.

### § 8. Limits (100)

- No silicon; real hardware is FPGA. Slow-corner frequency. CAN/USB/Ethernet
  scope. X-ray out-of-family rate. Bounded program proofs. Anything the
  bench could not show (e.g. Ethernet to a laptop if 3d failed).

### § 9. Built with AI, and trying it (100)

- Three sentences consistent with ai-usage.md: Claude wrote the code and
  docs; the owner directed and ran the hardware; nothing rests on the AI's
  word. Builder-and-sceptic reviews for the late features.
- Playground, X-ray explorer, `./reproduce.sh`, FPGA ports.

## Figures to make

| # | Figure | Source | Status |
|---|---|---|---|
| F1 | Scope ladder, 20 µs/div, infinite persistence | bench 2a `2a_ladder.png` | needs lab |
| F2 | Edge close-up, 2 ns/div | bench 2a `2a_edge_spread.png` | needs lab |
| F3 | Scope decoder strip: SPI / I2C / UART | bench 2b screenshots | needs lab |
| F4 | Protocol table with evidence column | write-up | write |
| F5 | Block diagram, v5 | redraw `figures/block-diagram.svg` | after go/no-go |
| F6 | v4 vs v5 table | write-up | after go/no-go |
| F7 | v5 layout with macros labelled (and chip art) | layout run | after GDS 3 |
| F8 | X-ray maps of three real USB-serial chips | bench 2d | needs lab |
| F9 | Simulated X-ray reference map | existing `xray-uart-glitch.png` | done |
| F10 | Classifier confusion matrix (sim + real captures) | classifier study | if classifier ships |
| F11 | Photo: TV remote cloned (bench setup) | bench 3a | needs parts |
| F12 | Photo: VGA picture on a real monitor | bench 3c | needs parts |
| F13 | Ethernet eye diagram (differential, persistence) | bench 2e | optional |
| F14 | Wireshark capture of a PEMU frame | bench 3d | optional |
| F15 | 10BASE-T waveform | existing `ethernet.svg` | done (could be replaced by F13) |

Keep to about eight figures in the write-up itself (F1, F3, F4, F5, F7,
F8, F10 or F12, F11); the rest go in the detailed docs.

## Claims and the evidence each needs

| Claim in the final write-up | Evidence needed | Source | If missing |
|---|---|---|---|
| "Every edge on a fixed grid, whatever the data" (shown) | Ladder + spread measurement | bench 2a | Say "simulated" and show the proof only |
| "Data cannot move an edge" (general) | Unbounded NI proof on the **final** RTL | `formal/ni_timing.v` CI run on v5 | Do not ship v5, or state the proof is on v4 |
| "Third-party instruments read PEMU's protocols" | Scope decoder screenshots; sigrok on exported CSV | bench 2b | Keep sigrok-in-simulation claim only |
| "A laptop talks to PEMU" | Terminal capture both ways | bench 2c | Drop; keep in limits |
| "X-ray fingerprints real chips" | Three maps + fits, run IDs | bench 2d | State simulation only (as today) |
| "Clones a real TV remote" | Video + TV responding | bench 3a | "In simulation" (as today) |
| "Measures a real LED strip's tolerance" | `xray ws2812` result | bench 3b | Omit |
| "VGA / music on real hardware" | Photo / video | bench 3c | Browser playground (simulation) |
| "Talks Ethernet to a laptop" | Wireshark capture | bench 3d | Keep in limits (as today) |
| "New features run on hardware" | `demo-all` log | bench 1a | Simulation label |
| "v5 runs every v4 program unchanged" | All v4 binaries + cosim/scenario tests pass on v5 | v5 CI | Do not claim |
| "v5 signed off" | Precheck, LVS, KLayout DRC clean; macros powered; GL at 3 corners | v5 layout CI | Ship v4 (`v4-final`) |
| v5 timing figures | STA typ ≥ +1.0 ns slack @ 50 MHz, slow ≥ 45 MHz | v5 layout CI | — |
| v5 on FPGA | 1a and 2a repeated on the v5 FPGA build | bench, 5–8 Jan | Say "v5 in simulation; v4 on the FPGA" |
| Classifier accuracy | ≥95% family accuracy (sim) and ≥90% held-out real captures | 14 Dec data gate + study | Drop the classifier entirely |
| "Stranger test: N of 10" | Committed judge results | `stranger/` | Say results pending — not acceptable at submission; fill in |
| 129 tests / 60 mutants / 26 sigrok checks | Rerun on the final RTL; update counts | CI | Use v4 numbers, labelled v4 |
