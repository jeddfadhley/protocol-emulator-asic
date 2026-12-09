# Sealed outside tests

The objection this answers: *Claude wrote the chip and its tests, so the
tests share its blind spots.* Here a model from a different vendor (OpenAI's
ChatGPT agent, "Astra") writes tests from the **public spec only**, without
seeing the implementation or our tests. We run them **unmodified** on the
Python model and the RTL, and publish every result.

## Layout

| Path | What | Leaves the repo? |
|------|------|------------------|
| `kit/` | what Astra gets: `BRIEF.md`, `API.md`, `spec/isa.md`, `spec/programming.md`, `tools/pemu_asm.py`, `examples/` | yes, as `kit.zip` |
| `kit.zip` | `kit/` zipped (no `__pycache__`) | uploaded to ChatGPT |
| `PROMPT.md` | the text pasted into ChatGPT, and how to answer questions | no |
| `run.py` | runs a returned set of tests on the model and the RTL | no |
| `harness/` | the adapter from API.md to our benches (`shim.py`), the model runner, the cocotb module | no |
| `selftest/` | tests we wrote from the spec as if we were Astra, to check the kit and the harness | no |
| `kit1b/`, `kit1b.zip`, `PROMPT1b.md` | round 1b (guided): same layout as `kit/`, with the current spec, a brief naming coverage areas, and API.md section 4a (aligned host access) | the kit, yes |
| `selftest1b/` | our tests of the round-1b kit and of aligned access, run on model and RTL | no |
| `received/<round>/` | Astra's files exactly as received, and `MANIFEST.sha256` | published |
| `results/<round>.md` | the generated results table | published |
| `results/<round>-triage.md` | our classification of every failure | published |

## What is in the kit, and why

- `spec/isa.md` and `spec/programming.md`: byte-for-byte copies of
  `docs/isa.md` and `docs/programming.md`. They name implementation files
  (`sw/pemu/model.py`, `sw/programs/`, ...) as text and link to other docs;
  none of those files are in the kit, and neither doc links to test code.
- `tools/pemu_asm.py`: a byte-for-byte copy of `sw/pemu/asm.py`. Included
  because it is self-contained (Python standard library only: `re`, `sys`,
  `dataclasses`, `argparse`) and only translates assembly syntax into the
  encodings that isa.md section 3 already publishes, plus a disassembler of the
  same table. It executes nothing and models no timing, FIFO, pin or DMA
  behaviour, so it reveals nothing beyond the ISA. Without it Astra's
  programs could fail to assemble, which would waste tests. It was written by
  the same author as the chip, so a shared encoding mistake is possible;
  API.md therefore tells Astra it may hand-encode words and that encoding
  cross-checks are in scope.
- `API.md`: the test interface. `examples/`: one worked example (UART TX bit
  time), written from the spec only.
- Not included, deliberately: `src/`, `test/`, `sw/tests/`,
  `sw/pemu/model.py`, `bench.py`, `periph*.py`, `scenarios*.py`,
  `sw/programs/`, `formal/`, and every other doc.

## The interface (API.md) and the harness

`harness/shim.py` implements API.md on two backends:

- **model**: a subclass of `ModelBench` (`sw/pemu/bench.py`). Host accesses
  are padded with idle clocks so that, as on silicon, an access is complete
  (including CTRL pulses that act "on the clock after the write") before the
  next one.
- **RTL**: a subclass of `RtlBench` (`test/rtl_bench.py`), the full chip
  (`tb.v`) with every host access over the real SPI pins at clk/8, on Icarus.

Both subclasses replace only the per-clock pin loop, so that both follow the
exact timeline in API.md section 5 (sample the pads in each half of the clock,
call the test's callbacks, apply the drive for the next rising edge). Nothing
in `src/`, `sw/` or `test/` is changed. An FPGA backend can implement the same
`SealedBench` hooks later (`_step` per clock, `write`/`read`/`raw_spi`).

## Procedure for a round

1. **Send.** Rebuild `kit.zip` if anything in `kit/` changed:
   `(cd sealed && rm -f kit.zip && zip -r kit.zip kit -x '*/__pycache__/*' '*.pyc')`.
   Record `shasum -a 256 sealed/kit.zip` in the results page. Upload it with
   the text from `PROMPT.md`. Keep the full chat transcript.
2. **Receive.** Save Astra's zip somewhere outside the repo. **Read every
   file before running anything**: it is code from outside the project, run
   on your machine. Reject (don't run) a file that does anything other than
   drive `bench` (file or network access, subprocesses, imports beyond the
   standard library), and say so in the results.
3. **Run.**
   `python3 sealed/run.py ~/Downloads/astra_tests_round1.zip --round round1`.
   The first run copies the zip and its contents into
   `sealed/received/round1/` and writes `MANIFEST.sha256` (sha256 of every
   file and of the zip) **before** any test runs. Every later run of the round
   checks the manifest first and refuses to run if any file changed. Each test
   then runs on the model (one subprocess per file, `python -I`) and on the
   RTL (one cocotb test per file, a fresh reset each). Options:
   `--model-only`, `--rtl-only`, `--only <substring>`. The RTL needs
   cocotb 2 and Icarus. If the checkout path contains a space, `run.py` works
   through a space-free symlink (`$PEMU_NOSPACE`, or one it makes in the temp
   directory).
4. **Triage.** `results/<round>.md` is regenerated on every run.
   `results/<round>-triage.md` is created once with one entry per FAIL/ERROR
   and is then edited by hand (later runs only append entries for new
   failures). Classify each as **chip bug**, **spec ambiguity**, **test
   misreads spec** or **bench/harness**, quoting the spec sentence that
   decides it. Also note whether the model and the RTL agree (if they don't,
   that alone is a bug on our side).
5. **Publish** `received/<round>/`, `results/<round>.md` and the triage, with
   the kit hash, the prompt and the chat transcript. Fix chip bugs in the
   next chip version and spec ambiguities in the docs, but keep the round's
   files as they were.

## Rules

- Never edit, rename, fix or drop a received test. A wrong test stays in
  the results with our explanation. (`run.py` enforces "unchanged" with the
  manifest.)
- A harness bug found by a test is fixed in `harness/`, never in the test,
  and the whole round is rerun; keep both result files.
- Don't send Astra anything outside `kit/`, and answer questions only from
  the kit's text (see `PROMPT.md`).
- Publish every result, including passes, errors and skips.

## Rounds

- **Round 1 (done, earlier revision).** Kit made from the docs of the previous revision (v4).
- **Round 2 = v5 additions** (the new kit was not made; the rerun of round 1 on v5 described here was run: [results/round1-on-v5.md](results/round1-on-v5.md)): a new kit from the
  v5 isa.md/programming.md (and assembler), a new brief that asks only for
  the v5 additions, a new chat (no memory of round 1). In the same step,
  **rerun the round-1 tests unchanged on v5** as a compatibility check:
  `python3 sealed/run.py sealed/received/round1/files --round round1 --results-as round1-on-v5`
  (the manifest is re-verified; the v4 results stay as they are). A round-1
  test that passed on v4 and fails on v5 is either an intended
  incompatibility (documented in the v5 spec) or a v5 regression. Note that
  `VERSION` changes, so a round-1 test that checks `VERSION == 4` is
  expected to fail on v5; classify it as intended.

## Self-test (done when the kit was made)

`python3 sealed/run.py sealed/selftest --round selftest` runs five tests we
wrote from the spec only, as Astra would, plus a copy of the kit's worked
example. Results: `results/selftest.md` and `results/selftest-triage.md`.

## Round 1b (guided, v4)

Round 1 was open (the tester picked the areas). The mutant run
(`results/round1-mutants.md`) showed the round-1 tests are strong on single
features and thin on interactions and same-clock collisions, which API.md
could not express: an ordinary host access lands at an unspecified clock.
Round 1b is a **guided** round on the same chip:

- `kit1b/BRIEF.md` names eight **coverage areas**, written as a coverage
  plan (same-clock host/engine/DMA interactions; every condition through
  every instruction form; differential pairs; late flags through every write
  path; DMA lengths and end conditions; configuration writes while running;
  wait timeouts; combinations of v4 features). It never names a mutant, a
  mutant's description, or which round-1 test missed what; every expected
  value must still come from the spec. Rules otherwise as round 1; up to 120
  tests.
- `kit1b/spec/` holds the **current** `docs/isa.md` and `docs/programming.md`
  (with the "Clarifications after an outside review" section). isa.md now
  names `sw/tests/test_spec_clarifications.py`; that file is not in the kit.
  `kit1b/tools/pemu_asm.py` is unchanged from round 1.
- `kit1b/API.md` = round 1's API.md plus **section 4a, aligned host access**:
  `bench.write_at(t, addr, value)` takes effect at rising edge `t` (the
  register holds the new value from clock `t`, a pin shows it in `pins` of
  clock `t`, a CTRL pulse acts at `t + 1`); `bench.read_at(t, addr)` loads
  at edge `t` (returns the value from just before edge `t`), commits at edge
  `t + 124` (FIFO pop, RAM_ADDR increment) and loads once more at
  `t + 128` (the SPI slave's trailing load; data discarded). `t` must be at
  least `bench.now + 400` (else `ValueError`).
- Harness (`harness/shim.py`): on the model, the bus cycles are issued at
  `self.cycles == t - 1` (and `t - 1 + 124`, `t - 1 + 128` for a read). On
  the RTL, the SPI transaction starts 195 (write) or 70 (read) clocks before
  the strobe clock, and **every aligned access is checked** by probing
  `pe_spi`'s `bus_we`/`bus_re`/`bus_rc`: if a strobe is not exactly where
  4a says, the test ERRORs with a harness message. Ordinary accesses and
  the per-clock pin loop are unchanged (the probe is off outside aligned
  accesses): round 1 re-run after the change gives the same status and the
  same clock count for every test on both backends
  (`results/round1-harness1b.md`: model 58 pass + 2 skip, RTL 60 pass).
- `run.py` gained `--kit kit1b` (which kit's assembler copy to compare) and
  `--received-dir` (self-tests keep their manifest under `build/`).
- Self-test: `python3 sealed/run.py sealed/selftest1b --round selftest1b --kit kit1b --received-dir sealed/build/received`
  (six tests: the kit's two examples, three same-clock collision tests
  derived from the spec, and the lead-time rule). Results:
  `results/selftest1b.md`.
- When the zip comes back: `python3 sealed/run.py ~/Downloads/astra_tests_round1b.zip --round round1b --kit kit1b`,
  then `python3 sealed/mutants.py --round round1b`.
