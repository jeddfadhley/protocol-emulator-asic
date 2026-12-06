# v5 parallel-branch agent briefs (ready to launch when stage 1b is green)

Common rules for every branch agent:
- Work in its own git worktree off the green stage-1b commit (e.g. `git worktree add ../pemu-v5-<x> -b v5-<x> <commit>`); never edit main or other branches.
- Implement exactly the stage section of docs/v5-stage-designs.md (address plan, encodings, module boundaries are fixed there — don't change them; if a change is unavoidable, stop and report).
- Keep every v4 program binary-identical in behaviour; update sw/pemu/model.py, asm.py, playground (docs/playground/pemu.js), tests, cosim, formal (incl. the pad-level proof scaffold) for the stage.
- Gates before reporting done: model tests, RTL cocotb (Verilator in CI where available), cosim, formal + sanity mutations, `gh workflow run gds-quick.yaml --ref v5-<x>` green with slack/utilisation reported.
- Commits end with "[skip ci]" + "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; push the branch; report ONCE (usage budget).
- Merge order (done by the coordinator, one at a time, quick layout after each): 2 -> 4 -> 3 -> 5.

## Branch A: stage 2 (CRC-32 + sticky-bit race fix), then stage 5 (receive line coding + clock recovery)
Stage 2 first (pe_engine.v only per the design); then stage 5 (new pe_line.v). Show: Ethernet FCS generated/checked on chip (eth_tx/eth_rx scenarios with on-chip FCS), the race fix (a test where new event and W1C land in one clock: new event wins), and for stage 5 a USB full-speed receive scenario, a 10BASE-T receive using the helper, and a ~25-word CAN receiver — each on model + RTL; mark anything untested on hardware.

## Branch B: stage 4 (third engine)
Third engine via the bank bit; IMEM 512x16 macro placement per design; parameterised pe_dma; 3-engine pin/flag priority; per-engine timing proof unchanged (ni_timing.v) and the pad-level miter extended to 3 engines. Show three protocols running concurrently (e.g. UART + SPI + WS2812) on model + RTL; quick layout utilisation and slack.

## Branch C: stage 3 (shared multiplier/MAC) + on-chip recogniser firmware
pe_mac.v per design (fixed latency, lowest RAM priority, DMA-fed RUN); prove fixed latency and non-interference (MAC state free in the miter). Firmware: the 128-run-window feature extractor + MLP inference using the artefacts from sw/pemu/nn (weights layout, bit-exact Python reference) — firmware result must equal the Python reference bit-for-bit on VAL recordings; end-to-end scenario: record unknown signal -> classify on chip -> load matching decoder -> decoder's checks confirm -> decode, with "not sure" when they disagree. Report cycles per inference.

### Branch C addendum (2026-12-05, from the 128-run check, sw/pemu/nn/WIN128.md)
Use weights128.json / recogniser.{hex,bin,json} / onchip.py, not weights.json. Design changes vs docs/v5-stage-designs.md stage 3: logits are 32-bit (two words each, stored over the feature area after the hidden layer; 0x373 holds votes); read the line level once after the first stored edge; shift level/period sums into 16 bits before LOG; a window that times out before 128 runs is discarded. Firmware must match recogniser_vectors.json bit-for-bit.

### Branch C addendum 2 (2026-12-05): variable-length windows per sw/pemu/nn/VARLEN-PLAN.md (32..128 runs, timeout close, two thresholds, layout v2). Firmware must follow the retrained artefacts once produced.

## Owner decision 2026-12-05: utilisation sweep 55–75%
After branches A, B and C are merged (and the stage-1 memory-block congestion is understood/fixed), run a gds-sweep on the merged v5 at target utilisations 55/60/65/70/75% (nosignoff first, then full sign-off on the best two). Report per point: route success, DRC/LVS, worst setup/hold slack at all corners, run time, congestion. Planning ceiling stays 65% until the sweep shows 70–75% is clean; any extra room may go to a larger recogniser or more memory (owner decides).

## Owner decision 2026-12-06: stage 6 (FOURTH ENGINE) is the chosen fill feature (not stage 7)
Purpose: recogniser on engines 0–2 while engine 3 decodes concurrently (fully standalone listen→identify→decode), 4 protocols at once, 4-voice music.
Go/no-go decided after the A/B/C merges (target ~10–12 Dec) against the stage-6 gates in docs/v5-stage-designs.md: utilisation ≤ 52% before it, typical slack ≥ +1.5 ns, slow corner ≥ 47 MHz (currently ~46.4 MHz: the −1.56 ns slow path must be fixed first), CI layout ≤ 3.5 h, detailed routing converges with zero violations, no slew/cap/antenna violations on macro pins. Branch can be built in parallel (same files as stage 4) starting once B is merged; merge only on Go.
