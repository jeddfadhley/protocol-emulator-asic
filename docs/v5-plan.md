# PEMU v5 plan (design memo, 5 Dec 2026)

Working branch `v5` (this worktree: /Users/jedd/IdeaProjects/pemu-v5). Fallback: tag `v4-final` / `main`, untouched and submittable.
Go/no-go 22 Dec 2026. Feature freeze 8 Jan 2027. Submit 15 Jan (deadline 18 Jan AoE).

## Macro facts (IHP SRAM, single port, synchronous, registered output: data valid 1 clock after address)
Source: IHP-Open-PDK ihp-sg13g2/libs.ref/sg13g2_sram (CMOS5L `sg13cmos5l_sram` links to it; see MikeKovetsky/proteus src/config.json).

| Macro RM_IHPSG13_1P_…_c2_bm_bist | size µm | area µm² | clk→DOUT typ/slow ns |
|---|---|---|---|
| 256x16 | 236.8 × 118.78 | 28,100 | 2.98 / 4.99 |
| 512x16 | 236.8 × 191.34 | 45,300 | 3.73 / 6.25 |
| 1024x16 | 236.8 × 336.46 | 79,700 | 4.25 / 7.12 |

Addr setup ≈0.52 typ/0.85 slow; DOUT max load 0.064 pF; input slew limit ≈0.476/0.595 ns. Signal pins Metal2 on one long edge; power vertical Metal4 columns (VDD!, VDDARRAY!, VSS!). Tie-offs: A_DLY=1, BIST pins 0, A_BM all ones, A_REN=~we (see thomasgilbert481/tt_um_loom src/loom_imem_macro.v). Power: Jane Street FAQ — the PDN "cuts its stripes around macros, which can leave the macro unpowered"; use an ExtendPowerStripes step; "don't edit only the LEF". Recipes: loom (one 512x16, aligned stripes FP_PDN_VPITCH 67.44 / VWIDTH 2.1 / VSPACING 3.52 / VOFFSET, custom pdn_cfg.tcl, two PDN_MACRO_CONNECTIONS per instance); MarcosAsh/protocol-emulator (3×512x16 along bottom edge, stripe + pin-buffer plugins, 48 MHz); wirelingo (3×256x32); escapement (256x32+1024x32); proteus (2×512x32, buffer on every macro pin, diode on every input). Common: MAGIC_EXT_ABSTRACT_CELLS ["RM_IHPSG13_.*"], Magic DRC off, illegal-overlap waived, KLayout DRC sign-off. Kdp1965 walkthrough: https://kdp1965.github.io/ihp-um-janestreet-prism/ihp_sram_macro.html

## Stage 1 (minimal risk)
- Memories: two 512x16 (one IMEM per engine) + one 1024x16 packet RAM (1,518-byte frame = 763 words fits). Delete pe_ram latches, pq_* write queue, read muxes. Fallback: 256x16 IMEMs if timing.
- Fetch: no extra pipeline stage. SRAM's internal address register replaces fetch_q: A_ADDR = next fetch address, A_DOUT = instr → clock-for-clock identical to v4 at CLKDIV=0. Keep ORIGIN add out of the DOUT→execute→next-PC→address loop: select among absolute candidates (hold, +1, wrap, trap, jump) with a late select.
- Host IMEM write takes the single port: an enabled engine freezes for one clock after a host write to its own IMEM (disabled-engine loading unaffected). Keep 0x00–0x3F window, add IMEM_PAGE (0x71 [2:0], reset 0) so v4 host code works.
- SRAM contents undefined at power-up (spec change: host writes before use; testbench/behavioural model preload).
- Packet RAM single port, priority host > DMA0 > DMA1. TX DMA two-step (read t, push t+1; room test counts in-flight word), 1 word/clock. RX writes direct. Host reads: pe_spi issues read address one clock before bus_re.
- ISA: all v4 binaries valid unmodified. PC 9 bits. JMP stays 6 bits within current 64-word page. New prefix `page n` = SET destination 7 (v4 reserved NOP): arms page for the next instruction only (lifecycle like wake). Far jump = page + jmp (one visible extra tick, constant time). Assembler must not insert it silently; provide explicit `ljmp` macro. TRAP reg: [8:0] trap addr, [11:9] WRAP_TOP high bits, [14:12] WRAP_BOTTOM high bits (v4 hosts write zeros → identical). mov/out pc keep low 6 bits, same page.
- Register map: VERSION=5. RAM_ADDR [9:0]. 0x6A/0x6B legacy DMA (128-word window, 255 forever). New DMAn_ADDR (0x72/0x74: [9:0], [15] DIR), DMAn_COUNT (0x73/0x75: [10:0], 0x7FF forever, wraps at 1024). New PC0/PC1 (0x76/0x77 RO 9-bit).

## Stage 2 (fill toward 58–62% utilization; ceiling ~65%)
1. CRC-32 (Ethernet FCS on chip), ~1k cells: CRC/CRCPOLY high halves in global regs; `mov crc, crc` op 3 swaps halves. DO.
2. Third engine + 512x16 + DMA channel (~0.14 mm²): if 9 Dec GDS green. Engines 2/3 via bank bit on 0x40–0x5F.
3. Protocol classifier (owner wants this): only if data gate passes 14 Dec (≥95% family accuracy sim, ≥90% held-out real captures incl. sigrok-dumps). Features: FSM over record.pasm intervals → log2 interval histogram per level, rate-aligned, + edge count + duty = 32 uint8. MLP 32→16→16 int8, weights (~800 B) in top of packet RAM (host-loaded, retrainable). One 8×8 multiplier + 20-bit acc, sequential, ~1,600 clocks (32 µs). NN_RESULT: class[3:0], margin, done; optional event flag. Optional config-script sequencer replays (addr,data) pairs from RAM to register bus → autonomous program switch / host-free boot. Lowest RAM priority; non-interference: DMA grants independent of its requests; classifier state free in miter. Wording: "triage", "we found no prior art".
4. Fourth engine: only if #2 routes <4.5 h with slack.
5. MAC instruction inside the single-cycle executor: DON'T (timing, re-proofs).
6. SHARED MULTIPLIER (owner decision 2026-12-05): a separate multi-cycle multiply-accumulate unit beside the engines, off the engine critical path, fixed latency (constant number of ticks regardless of operands, so timing stays data-independent and provable). Shared by the classifier (its 8x8 MAC becomes this unit, e.g. 16x16 signed, 32/40-bit accumulator) and by the engines through a register/FIFO-style interface (e.g. operands written via a destination, result read after a fixed N ticks), arbitration fixed-priority with constant timing (or per-engine slots). Build it with the classifier if the data gate passes; if the classifier is dropped, still worth building only if area/timing allow after the third engine. Prove: fixed latency, no effect on pin timing, arbitration independent of operand values.

## Proofs
Fetch-address property via abstract SRAM with ghost address register. Re-prove tick spacing (freeze exception), page lifecycle, TX DMA in-flight, one port op per clock / priority, host read prefetch. Pad-level two-copy miter at tt_um_* from day one (extend formal/ni_pad.v when it exists on main): IMEM equal, packet RAM/FIFOs/pins/classifier free; observe uo_out[6:0], uio_out, uio_oe incl. late path; keep 9 vacuity mutations, add page and freeze ones.

## Artefacts
RTL: pe_core.v, new pe_sram.v (macro / behavioural / PEMU_LUTRAM→inferred BRAM), pe_engine.v, pe_dma.v, pe_spi.v, project.v, macro blackbox + behavioural (-DFUNCTIONAL). Flow: info.yaml, src/config.json (MACROS, PDN keys, PDN_MACRO_CONNECTIONS, pdn_cfg.tcl, obstructions, abstract cells), test/Makefile, gds.yaml; chip art re-fit or drop. SW: model.py, asm.py (page, ljmp, MAX_WORDS), host.py/hostapi.py, eth.py, autodetect.py, fpga.py, sw/board. Playground pemu.js/check.js/data.js. Tests: test.py, test_cosim.py, tb.v, sdf.mk, mutate.py, sw/tests, fpga/test, three FPGA tops. Formal: run.sh, ni_timing.v, ni_pad.v, ni_sanity.sh, formal/prog. Docs: isa.md, verification.md, writeup.md, info.md, programming.md, ethernet.md, fpga.md, judges.md, instruments.md, ai-usage.md, README, reproduce.sh.

## Dates
6–8 Dec memory swap, ISA untouched (page 0 only), loom stripe recipe, macros along bottom edge. 9 Dec first GDS. 10–13 Dec ISA/model/asm/cosim/formal/CRC-32. 14 Dec classifier data gate. 16 Dec GDS 2. 17–20 Dec third engine, classifier RTL if gated. GDS 3. 22 Dec go/no-go: precheck/LVS/KLayout DRC clean, macros powered; no slew/cap violations on macro pins; GL tests pass; typ slack ≥ +1.0 ns @50 MHz and slow corner ≥45 MHz; every v4 program binary-identical and all cosim/scenario tests pass; engine + pad proofs + sanity pass; CI layout <4.5 h. 23 Dec–8 Jan timed GL 3 corners, FPGA BRAM port, playground, showcase firmware, real-capture study, docs.

## Risks
Engine loop timing via SRAM; macro power/LVS; slew/cap/antenna on macro pins; X from uninitialised SRAM in GL; Metal3 congestion >60%; silent v4 incompatibility; classifier overclaim; schedule.

## Decision 2026-12-05 (owner): the protocol recogniser goes ON the chip, as firmware
Round 3 (sw/pemu/nn/ROUND3.md): on the fresh real test, voted, 98.3% right when answering at 71.4% coverage; FRESH-IR 97.6% / 80%; failed the declared gate only on simulated accuracy (89.7% < 95%). Owner judged a host-only tool unimpressive and chose on-chip for novelty, paired with the rule-based recogniser.
Plan: no dedicated NN block. Build the SHARED fixed-latency multiplier (stage 2 item 6) with a MAC path fed by the two DMA streams (weights stream + feature stream, re-read per neuron), so an engine program runs the MLP from packet RAM; features computed live per edge by firmware (histogram counters in RAM), raw recording not stored; weights (1,534 B = 767 words) + features fit the 1,024-word RAM. Pair with rules: the net's class selects a decoder program; the decoder's own parity/CRC/framing confirms; disagreement -> "not sure". Demo on the FPGA with bench recordings (BENCH-TEST). Claim wording: triage on chip, retrainable, honest gate result; "we found no prior art".

## Staged ladder and parallel plan (owner decision 2026-12-05)
Maximal, but staged: each stage merges only when quick layout + tests + proofs are green; stop at the first stage that breaks. Stages 2-5 are built IN PARALLEL on separate branches off the green stage-1 commit, then merged one at a time (quick layout check after each merge).
| Stage | Content | Target |
|---|---|---|
| 1 | SRAM memories (in progress) | ~8 Dec |
| 2 | CRC-32 + sticky-flag write-1-clear race fix (new event wins) | parallel, ~12 Dec |
| 3 | Shared fixed-latency multiplier + DMA-fed MAC; NN recogniser as engine firmware | parallel, ~15 Dec |
| 4 | Third engine (+512x16 IMEM, DMA channel, bank bit) | parallel, ~15 Dec |
| 5 | Hardware line coding (NRZI, bit-stuffing, Manchester) + clock recovery helper | parallel, ~17 Dec |
| 6 | Fourth engine (if room/margin) | ~20 Dec |
| 7 | Larger memories (if room) | ~20 Dec |
Gate A 22 Dec (stages 1-4 must be green; else ship last green stage). Gate B 4 Jan hardware freeze. Final GDS + timed GL + FPGA + Astra round 2 by ~8 Jan. Submit 15 Jan.
Speed-ups: Verilator for RTL tests/lockstep (CI), gds-quick (~17 min) per iteration, gds-sweep, all heavy checking on GitHub, Fable designs all stages up front (docs/v5-stage-designs.md), agents report once and stay quiet (usage budget: owner + father share the plan; halt new agents at 60%).

## Owner decisions 2026-12-05 on docs/v5-stage-designs.md (all four accepted)
1. Stage 1b (serial, before any parallel branch): 9-bit PC + page prefix, wide DMA registers, PCn, BANK (0x78), FEATURES (0x7D), engine `ext` input, pe_core hook anchors, formal/ni_pad.v scaffold.
2. Recogniser stores a 128-run window (bit-exact with the trained net); re-run VAL on 128-run windows first, retrain if accuracy drops.
3. Stage 5 = receive-side line-coding/clock-recovery helpers only.
4. Stages 6 and 7 are either/or (fourth engine OR larger RAM), decided by measured utilisation/slack.

## Merge log (A/B/C into v5)
Order B (stage 4) -> C (stage 3) -> A (stages 2 + 5). B first because it changes the structure the
others plug into (three engines: the MAC owner decode and pe_line are then built for three engines
once, as docs/v5-stage-designs.md section 7 intends). C before A follows the design's 3-before-5.
A is one branch with stage 2 and stage 5 commits interleaved, so stage 2 lands with it instead of
first; it touches only pe_engine (no overlap with B).

- 2026-12-06, merge B (`8d17c9b`). Conflict only in src/config.json + src/pdn_cfg.tcl (forced: v5's
  floorplan F1 vs B's engine-2 macro on the old spread floorplan). Resolved with the four-macro
  mirrored F1 row (k = 8, 12, 16, 20, y 3.78), the only 4-macro placement with zero global-route
  overflow for A+B+C in docs/v5-layout-notes.md; all other layout settings unchanged. RTL after the
  merge is identical to v5-b, so v5-b's pad-level proof results carry over. Local checks: pytest
  386 passed; lockstep cosim (150 seeds x 3,000 clocks) 3/3; chip tests over SPI 137 pass, 1 skip;
  formal/run.sh (DEPTH 16), ni_run.sh, ni_sanity.sh pass.
- 2026-12-06, merge C (`b95f83a`, follow-ups `de18a0d`, `b80f379`, `67ea3bb`). Conflicts resolved
  for three engines: MAC owner decode for engines 0-2 (OWNER 3 owns nothing until a 4th engine),
  engine 2 gets the MAC ports, FEATURES 0x001A, model/playground/tests to match; pad-level proof
  extended for the MAC (outputs cut as free per-chip data, mput/mget a decision in theorem P,
  excluded from theorem C). Bugs found and fixed: recogniser chip mode on three real engines
  (X left at the GIVE target; host missed the end of a window, engine 0 consumes flag 3); the
  playground trace wrote MAC_CTRL, which the playground does not model. Not a firmware bug but a
  finding: the end-to-end UART test failed on v5-c itself because the shipped weights are now
  round 6's r6_ft, which answer "not sure" on that line (margins 2-28 < t 32; r5_irall gave 3/5
  NRZ). Chip == onchip.py reference in every case; decoder-path tests now pin r5_irall, a new test
  checks r6_ft against the reference (owner decision below). Local checks: pytest 644 passed (all
  80 recogniser vectors x 3 modes, bit-exact with r6_ft); lockstep cosim 6/6 (150 seeds; recogniser
  lockstep host + chip modes incl. three engines; 4 vectors on RTL; end to end on RTL); chip tests
  137 pass, 1 skip; formal/run.sh, ni_run, ni_sanity, mac_run pass; pad-level proofs xh, pins,
  P, C, uart all pass (26 min) and 46/46 pad sanity mutations caught.
  **Owner decision:** r6_ft does not recognise the synthetic 8N1 UART demo that r5_irall did.
- 2026-12-06, merge A (`0b93d1f`). Resolved for three engines and the MAC: a pe_line for engine 2
  (its registers with BANK = 3), read mux for engine 2's block and extension registers,
  FEATURES 0x001F (CRC32, MAC, LINE, three engines); model/playground per-engine Line and
  reg_engine(); host ext_writes reach engine 2; lockstep line test drives all three decoders.
  Pad-level proof extended for stage 5 (line decoder outputs cut as free per-chip data; each
  engine's decisions read its own pin view; MOV PC from CRC follows CRC_FCS). Local checks: pytest
  713 passed; cosim 8/8 (incl. S2 race and S5 line lockstep, lines 0/1/2 all exercised); chip
  tests 146 pass, 1 skip; formal/run.sh, ni_run, ni_sanity, mac_run pass; pad-level proofs
  xh, foot, pins, P, C, uart pass (28 min); pad sanity 48/48 caught. Every v4 program: the v4
  scenario/chip tests and lockstep pass unchanged (stage 2's CRC32/CRC_FCS bits default 0).
- 2026-12-06, after the merges: round 7's **L1 vote rule** (owner decision; `e788e48`, test
  `6e6b378`): the wire answers when every answering window names the same class and at least 2 do;
  weights stay r6_ft. onchip.vote, firmware vote segment, tests (model, host mode, chip mode on
  three engines, RTL replay) agree; vectors unchanged. Round-7 files from v5-nn7 13fd764 brought
  over as is (ROUND7.md, R7_DATA.md, round7.py, r7data.py, r7 split/files, captures readers,
  ci_search hooks, tests); the rest of L6 not adopted. Merged **v5-irdrop** (`423573e`: notched
  SRAM LEFs, IR-drop report and strict grid check back on). Lockstep: directed rare items so
  every shard covers GIVE and WAKE-ended WAIT. Local checks on the L1 state: pytest 730 pass;
  cosim 9/9 (incl. test_recogniser_vote_l1 on RTL); chip tests 146 pass, 1 skip; formal/run.sh,
  ni_run, ni_sanity, mac_run pass; random lockstep 50 seeds + rare items pass. Mutations: the 8
  stage 2/3/5 mutants all killed. **Layout:** gds-quick 47647369002 (55d9db2) stopped at global
  routing, GRT-0116, overflow 1,735 at density 65 (a full home run: 1,733). Density was not
  changed on v5 (owner decision; int-abc routed at 60).
- 2026-12-06 evening: **program proofs** (owner decision). Main's uncommitted formal/prog work
  finished (i2c cover step 146) and run: on main all eight programs prove and 8/8 sanity mutants
  are caught (committed on main as `e8dae0d`, not pushed: pushing main was not permitted to this
  agent). On v5 the specs were adapted (9-bit fetch, the instruction SRAM's address register,
  new engine ports tied off) and v5 got main's fixed spi_master (594c26c as `d6d1b24`); all eight
  prove, 8/8 sanity caught. reproduce's program stage now runs uart_tx + eth_tx. **r6_ft decision**
  recorded in ROUND6.md (`e9ecade`). Layout: gds-quick 47652748555 at density 60 (run-time
  override) also stopped at global routing, overflow 838 (65: 1,735).
- 2026-12-06 evening: merged **v5-meminit** (`bdd0584`; SRAMs start random or X in a test mode,
  write-before-use rule, test_power_up_quiet, a meminit CI job) plus `a582388` (the L1 RTL test
  calls power_up, since the bench no longer clears memories). Full local suite on this content:
  pytest 735 passed; cosim 9/9; chip tests 152 pass, 1 skip; formal/run.sh, ni_run, ni_sanity,
  mac_run pass.
- 2026-12-06 night: merged **v5-speed** (`d57c58d`, head d09a7b1: registered host bus decode, pe_line
  sample restructure, early differential-pair rule, SRAM pin buffers, slow-corner flow settings;
  50 MHz after full routing on two layouts, see docs/v5-layout-notes.md). No conflicts;
  src/config.json and pdn_cfg.tcl exactly as on v5-speed. Checks on the merge: all eight program
  proofs pass (pe_spi, pe_line and the differential-pin rule changed underneath them); pytest 735
  passed; cosim 9/9; chip tests 152 pass, 1 skip; formal/run.sh, ni_run, ni_sanity, mac_run pass.
  reproduce run 47676056618 (before this merge) was cancelled after 4 h; its co-simulation stage
  read FAIL only because it required exactly 3 tests (fixed). Formal 6/6, NI 2/2 + 13/13 and chip
  tests 152/152 passed in that run.
- 2026-12-07: **merged main into v5, then v5 into main: v5 is now the main chip** (owner approved;
  tags `v4-final` = v4 sign-off, `v4-main-final` = main's last v4 head). Merge `9b8967d`: formal/,
  isa.md (already had main's 14 clarifications), RTL and config as v5; main's music, sigrok,
  stranger, Verilator/mutation/nightly workflows taken. Fixes for v5 found by the suite: the sound
  card's ring (v5's RAM_ADDR no longer wraps at 128: ring = the whole 1,024-word RAM via the wide
  DMA registers; host chunks <= 64 words since host RAM writes take the one port first) and main's
  spec-clarification tests updated for v5's documented changes. Local checks: pytest all pass
  (827, 6 skipped); chip tests 157 pass, 1 skip; cosim 9/9; formal/run.sh, ni_run, ni_sanity,
  mac_run pass. Program proofs not rerun: the engine RTL and the eight proved programs are
  unchanged by the merge (only dac.pasm was added).
