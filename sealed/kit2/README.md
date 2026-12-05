# kit2: the round-2 (v5) sealed test kit — DRAFT

> **DRAFT. Do not send this kit to anyone until the merged v5 chip is green
> (stages merged, quick layout, model/RTL/cosim tests and proofs pass) and
> every step of "Finalisation" below is done.** Written on 2026-12-05
> against branch `v5` (stage 1b) and the stage branches `v5-a` (stages 2 and
> 5), `v5-b` (stage 4) and `v5-c` (stage 3) as they were that day, before
> any of them merged. This file is for the project only: it is **never**
> in the zip (`sealed/kit2_build.py` ships a fixed whitelist of files).

## What is here

| Path | What | Ships? |
|------|------|--------|
| `BRIEF.md` | the tester's brief: v5 coverage areas, rules, what to return | yes |
| `API.md` | round 1b's API plus section 4b (engine 2, IMEM pages, `FEATURES`, `bench.require`) and the v5 notes in 3 and 4a | yes |
| `spec/v5.md` | **the v5 additions as normative spec text**, written for an outsider, separated from the implementation; each feature in a `<!-- stage:SX -->` block | yes (stage-filtered) |
| `spec/isa-v4.md`, `spec/programming-v4.md` | byte copies of kit1b's spec (main's clarified v4 `docs/isa.md` and `docs/programming.md`) | yes |
| `examples/` | kit1b's two examples (spec references renamed to `isa-v4.md`) and two v5 examples (far jump; IMEM write costs a clock) | yes |
| `tools/pemu_asm.py` | the reviewed copy of the chip's assembler; the build refuses if the chip's `sw/pemu/asm.py` differs | yes (the chip's copy) |
| `README.md` | this file | **no** |

Around the kit, in `sealed/`:

| Path | What |
|------|------|
| `kit2_build.py` | builds `kit2/build/kit2/` and `kit2.zip` from the whitelist: keeps the chosen stages' blocks, refuses `OPEN` markers and a changed assembler (unless `--draft`), prints sha256 of every file and of the zip |
| `harness2/` | the v5 shim (`shim.py`) and runners: round 1b's harness plus engine 2, IMEM pages, `features()`/`require()`, and the v5 SPI pre-read (`bus_pre`) in the aligned-read model and probe |
| `run2.py` | round 1b's `run.py` with `harness2/`, the v5 RTL file list (whatever `pe_sram`/`pe_mac`/`pe_line` exist) and `--chip DIR` (run on another checkout, read only) |
| `mutants2.py` | **MUTANTS2**, 40 hand mutants of the v5 features, declared now (before any round-2 outside test exists), tagged by stage, with anchors for the pre- and post-stage-4 RTL; and the scorer |
| `selftest2/` | our own spec-only tests of the kit and harness: kit1b's six (unchanged API), the four kit2 examples, and one per v5 block (`FEATURES`, wide DMA, CRC-32, MAC, engine 2, line decoder) |
| `PROMPT2.md` | the text the owner pastes, the rules for answering questions, and the owner's checklist |

## Status on 2026-12-05 (draft checks)

- **Shim self-test**, `python3 sealed/run2.py sealed/selftest2 --round selftest2 --received-dir sealed/build/received [--chip ../pemu-v5-X]`:
  - `v5` (stage 1b): model 10 pass + 4 skip, RTL 10 pass + 4 skip (the four v5-block tests skip: `FEATURES` = 0x0010).
  - `v5-a` (S2 + S5, `FEATURES` 0x0015): model and RTL 12 pass + 2 skip.
  - `v5-b` (S4, 0x0018): model and RTL 11 pass + 3 skip.
  - `v5-c` (S3, 0x0012): model and RTL 11 pass + 3 skip.
  So every v5 block's selftest passes on the branch that has it, on both
  backends, and the aligned-access probe (now including `bus_pre`) matched
  on every aligned access. Results: `sealed/results/selftest2*.md`.
- **MUTANTS2 anchors**, `python3 sealed/mutants2.py --check --chip DIR`: all
  40 apply exactly once and build on the branch that has their stage (15 on
  `v5`, +12 on `v5-a`, +5 on `v5-b`, +8 on `v5-c`).
- **Scorer smoke run** (`--round selftest2`, on `v5`): control passes;
  3/15 killed by our 14 smoke tests (expected: they are a harness check, not
  a test suite). `sealed/results/selftest2-mutants2.md`. This is not a
  measurement of anything; the real run uses Astra's tests on the merged chip.
- **Not done** (needs the merged chip): everything in "Finalisation".

## Open spec questions (for the branch agents; each must be settled before sealing)

`spec/v5.md` carries an `<!-- OPEN:Qn -->` marker where its text depends on
the answer; `kit2_build.py` refuses to build a final kit while any is left.
Where the RTL and model already agree, the draft text says what they do and
the question is whether that is intended and documented in `docs/isa.md`.

1. **Q1 — v5's `docs/isa.md` is missing main's 14 clarifications.** Main
   added "Clarifications after an outside review" after `v5` branched; v5's
   isa.md does not have them (kit2 ships main's clarified v4 text as
   `isa-v4.md`, so the kit is consistent, but the project's own normative
   doc is behind). Merge them into v5's isa.md, with point 11 (sticky-bit
   clear) flipped by stage 2 and point 14 (MOV op 3) changed for `CRC`.
2. **Q2 — stage 3 (MAC) has no spec text in `docs/isa.md`.** `sw/pemu/asm.py`
   and `src/pe_mac.v` on `v5-c` cite "docs/isa.md section 8", which does not
   exist. kit2 section 7 was written from v5-stage-designs.md 3.1 and the
   pe_mac.v header; branch C should check it line by line and put the
   normative text in isa.md.
3. **Q3 — PC wrap from 511 to 0, and wrap points split over PROG and TRAP.**
   Draft: `PC + 1` mod 512; `WRAP_TOP`/`WRAP_BOTTOM` = TRAP high bits ++ PROG
   low bits whatever order they are written in. Confirm and document.
4. **Q4 — `page` details.** Draft: imm[4:3] ignored; armed page kept during
   the next instruction's delay ticks and stall ticks, dropped by its
   completion, a trap, restart, or a cancelled (skipped) next instruction; a
   trap never uses it. RTL agrees as read; isa.md says only part.
5. **Q5 — where the 9-bit PC shows.** `STATUS` keeps v4's layout with
   `PC[5:0]` only (RTL), and `PCn` is the PC before the `ORIGIN` offset.
   isa.md says "the engine's 9-bit PC" only. Intended?
6. **Q6 — legacy DMA view and windows.** Draft (from pe_dma.v): a
   `DMAn_COUNT` write keeps the window; a legacy write puts a wide channel
   back in the 128-word window with `ADDR[9:7]` = 0; the legacy read shows
   `ADDR[6:0]` only; `DMAn_ADDR` reads `{DIR, 0, ADDR}`. None of this is in
   isa.md.
7. **Q7 — rewriting a running program.** Draft says "an instruction executes
   with the word that was in memory at its fetch". What happens when the
   host writes the very word the engine fetches next (old or new word after
   the frozen clock)? Not verified; settle and test.
8. **Q8 — the race fix has no `FEATURES` bit.** It ships with stage 2, so
   the draft ties it to `FEATURES.CRC32`. If stage 2 were split, a host
   could not tell. Keep the tie (and say so in isa.md) or add a bit.
9. **Q9 — `MAC_CTRL` write during a command.** pe_mac.v abandons the
   command (comment only); an `mput` completing in the same clock is lost
   although the engine moved on. Intended? Document in isa.md.
10. **Q10 — MAC busy time, exactly.** The design table gives "busy clocks";
    the draft defines: accepted at the `mput`'s edge t, busy in clocks t ..
    t+B-1, an `mput`/`mget` on the tick at edge e stalls for t+1 <= e <=
    t+B, results in place at edge t+B (selftest confirms B = 2 for MUL on
    `v5-c`, model and RTL). Also: `UA`/`UB` are applied when MULA/MUL are
    issued but when RUN reads its words. Confirm as the normative rule.
11. **Q11 — third engine.** (a) `EN2` is only in `CTRL2`, so no single write
    enables engines 0, 1 and 2 together; the only way to make them tick
    together is to enable all, then restart all with one `CTRL` write
    (engine 2 runs in between). Intended? (b) after S4 + S5 merge, does
    engine 2 get a line decoder (design: one per engine; branch A builds
    two)? (c) after S3 + S4, can `MAC_CTRL.OWNER` = 2 (branch C has
    `HOOK:S4 owners 2, 3`)? (d) `IMEM_SEL` on a two-engine chip reads [1:0]
    only; with three, [2:0].
12. **Q12 — line decoder timing.** Draft: sample in clock s, pins 12-14
    change at edge s+1, an instruction on a tick at edge s+2 sees them; L is
    the synchronised (or loopback) pin; SE0 uses the pins without `INV`.
    Confirm against model/RTL and put it in isa.md.
13. **Q13 — assembler syntax.** `ljmp` puts the side-set on both words and
    the delay only on the `jmp`; `mov crc, crc swap`; `mput mac.x, src` /
    `mget dst, mac.q`. Confirm these are final (the kit's tools/pemu_asm.py
    must be the merged assembler).
14. **Q14 — `LOCKED` is never 1 for NRZ or NRZI.** In both pe_line.v and the
    model's `Line`, `unlocked` is set while disabled and only updated by
    Manchester/biphase samples, so `LOCKED` = `!unlocked && quiet < 8` stays
    0 for CODE 0 and 1. The draft spec states the general rule (which the
    chip would fail for NRZ/NRZI). Bug or undocumented rule? Decide before
    sealing (if it stays, an outside test will rightly fail it).
15. **Q15 — enabling a line decoder.** isa.md only recommends writing
    `LINECFG` with `EN` = 0 first. What exactly happens if `EN` is set in the
    first write (the "previous level" is the level at the clock of the
    write)? Also `SAMPLE` = 0 (sample at the phase wrap) and `BITINC` = 0
    (never samples): state them.
16. **Q16 — merged `FEATURES` value.** Each branch sets its own bits (`v5-a`
    0x0015, `v5-b` 0x0018, `v5-c` 0x0012); the merge must OR them (0x001F
    with all stages). The localparam line will conflict in every merge.
17. **Q17 — pre-read on the discarded load.** The SPI slave's trailing load
    at the end of every read transaction (word never clocked out) also
    pre-reads the RAM for `RAM_DATA`, stealing one DMA/MAC slot (probed on
    the RTL). Harmless, but say it in isa.md (the draft does).
18. **Q18 — `start()` for engine 2 in the API.** The draft API's
    `bench.start(mask)` with bit 2 writes `CTRL` (with RESTART2) then `CTRL2`
    (EN2 + RESTART2), so engine 2 starts later than 0/1 by an unspecified
    time. Owner: acceptable for a convenience call?
19. **Q19 — host write vs engine at the same edge for `V`/`H`.** pe_engine.v
    writes `CRC_X` "last, so the host wins"; the draft says the host wins for
    both halves (and for a swap). Check `V` and document.

## Finalisation (do in this order, after the merged v5 is green)

1. **Settle every open question** above with the branch owners; update
   `docs/isa.md` on v5 (normative) and then `spec/v5.md` so the two agree;
   delete each `<!-- OPEN:Qn -->` marker as its question is settled. Diff
   `spec/v5.md` against the merged isa.md section by section.
2. **Regenerate the spec for the merged features:** decide which stages
   merged (read `FEATURES` on the merged RTL and check the files), then
   `python3 sealed/kit2_build.py --stages S1,S1b,<merged stages> --draft`
   and read every `WARNING ... mentions a dropped section` line; edit the
   S1/S1b text that still mentions a dropped feature (engine 2 mentions in
   sections 1-5, for example).
3. **Assembler:** review `git diff` of the merged `sw/pemu/asm.py` against
   `kit2/tools/pemu_asm.py`, then copy it over (the build refuses until they
   match). Re-run the four `examples/` with the merged assembler.
4. **Rerun the shim self-test on the merged chip**, both backends:
   `python3 sealed/run2.py sealed/selftest2 --round selftest2-merged --received-dir sealed/build/received`.
   Every test must pass, or skip only for a block that is not merged. Also
   rerun rounds 1 and 1b unchanged on the merged chip as the compatibility
   check (README "Rounds"; `--received-dir` pointing at main's
   `sealed/received`, `--results-as round1-on-v5` / `round1b-on-v5`).
5. **Re-anchor MUTANTS2:** `python3 sealed/mutants2.py --check`. Every
   mutant of a merged stage must apply and build. If a merge rewrote a line,
   add an anchor that makes **the same fault** (the description must not
   change) and record it in `sealed/results/round2-mutants.md` before
   sending the kit. Do not add, drop or re-describe mutants after this step.
6. **Freeze:** commit `spec/v5.md`, `BRIEF.md`, `API.md`, `examples/`,
   `tools/pemu_asm.py`, `harness2/`, `mutants2.py` on the merged branch, then
   build the final kit: `python3 sealed/kit2_build.py --stages ...`
   (without `--draft`; it refuses OPEN markers and a changed assembler).
7. **Fingerprint:** record the printed sha256 of `kit2.zip` and of every
   file, the git commit and `FEATURES`/`VERSION` of the merged chip in
   `sealed/results/round2.md` (the run writes the rest), and tag the commit
   (for example `astra-round2-kit`).
8. **Zip and hand over:** `sealed/kit2.zip` with `sealed/PROMPT2.md` (its
   checklist) to the owner. Remove the line "DRAFT" from this README's title
   only after the zip is sent, and say when.
