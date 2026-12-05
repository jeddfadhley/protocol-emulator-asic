# Prompt for Astra, round 2 (v5) — paste as-is, with kit2.zip attached

> Use this only with the **final** `sealed/kit2.zip` (built by
> `sealed/kit2_build.py` without `--draft`; see `sealed/kit2/README.md`,
> "Finalisation"). While the kit is a draft, do not send anything.

Attach `sealed/kit2.zip` to a **new** chat (ChatGPT, agent mode), then paste
everything between the two lines below. Do not add links to the project, its
repository or its website, and do not attach anything else.

---

I've attached `kit2.zip`. It contains the public specification of a small
chip called PEMU, version 5 (`spec/v5.md` is the normative specification of
what v5 adds and changes; `spec/isa-v4.md` is the normative v4 specification
it builds on; `spec/programming-v4.md` is the programmer's guide), a test
interface (`API.md`), the chip's assembler (`tools/pemu_asm.py`), four
example tests, and your brief (`BRIEF.md`).

The chip and all of its existing tests were written by another company's AI
model. I want an independent check: you write tests **from the spec only**,
and I run them **unmodified** against the chip's Python model and its RTL
simulation and publish every result, pass or fail.

This round is about the **v5 additions**. `BRIEF.md` lists the coverage
areas. They tell you where to look, not what the chip does; every expected
value must still come from the spec text. `API.md` section 4a (aligned host
access: `bench.write_at(t, ...)` and `bench.read_at(t, ...)` place a host
register access at an exact clock) and section 4b (v5: engine 2,
instruction-memory pages, `bench.require`) are the tools for that.

Please:

1. Read `BRIEF.md`, then `API.md` (all of it, especially sections 2, 3, 4a,
   4b and 5), then `spec/v5.md` and `spec/isa-v4.md` in full (including the
   "Clarifications" section at the end of `isa-v4.md`), then
   `spec/programming-v4.md`.
2. Write 60 to 120 tests over the coverage areas in `BRIEF.md` (at least
   five per area; up to a fifth elsewhere), aiming to find places where the
   chip might not do what the spec says. Each test is one Python file in the
   format in `API.md` section 1, cites the exact spec sentence it checks,
   derives its expected values from the spec text (show the derivation,
   including the clock arithmetic for aligned accesses, in `EXPECT:`), and
   says how unambiguous the spec is on that point (`CONFIDENCE:`). Start
   each test of an optional block with `await bench.require(...)` as
   `API.md` 4b says.
3. Check every assembly program with `tools/pemu_asm.py` (or hand-encode it
   from the spec's encodings) and make sure every file is valid Python. You
   cannot run the chip; do not guess or tune values to what you think it
   does.
4. Return one zip, `astra_tests_round2.zip`, with `tests/`, `INDEX.md` and
   `NOTES.md`, as `BRIEF.md` describes.

Rules: use only the files in the zip. Do not search the web for this chip or
its source code, and do not ask me for the implementation, the Python model or
the existing tests. If something in the spec or in `API.md` is ambiguous,
don't ask me to settle it: write down your reading, mark the test's
confidence accordingly, and list the ambiguity in `NOTES.md`. That is a
useful result in itself.

---

## If Astra asks questions mid-task

Same as rounds 1 and 1b: answer only from the kit's text ("v5.md section X
says ...", "API.md 4b says ..."). Do not explain the implementation, do not
confirm or deny what the chip does, do not name or hint at specific bugs,
mutants or earlier results, and do not share any file outside the kit. If
the question shows the spec or the API is unclear, reply "please treat that
as an ambiguity: pick a reading, mark the confidence, and list it in
NOTES.md", and keep a copy of the question for the results page.

## Owner checklist

**Before sending**

1. Make sure `sealed/kit2/README.md` says the finalisation is done (all
   eight steps) and `sealed/kit2.zip` exists (not `kit2-DRAFT.zip`).
2. Note the sha256 of `kit2.zip` that `kit2_build.py` printed (also in
   `sealed/results/round2.md`). On a Mac: `shasum -a 256 sealed/kit2.zip`
   must print the same.
3. Open a **new** ChatGPT chat in agent mode (no memory of earlier rounds;
   if memory is on, say so in the results). Attach only `kit2.zip`. Paste the
   text between the two lines above, unchanged.
4. Keep the whole chat open until the end; at the end, save or share-link
   the transcript (it is published with the results).

**While it works**

5. If it asks something, answer only as "If Astra asks questions" says, and
   copy each question and answer into a note for the results page.

**When it is done**

6. Download `astra_tests_round2.zip` to `~/Downloads/`. **Do not unzip it
   into the repo and do not open or run the files.**
7. Give Claude the path. Claude reads every file first (outside code), then
   runs:
   `python3 sealed/run2.py ~/Downloads/astra_tests_round2.zip --round round2`.
   The first run copies the zip byte for byte into
   `sealed/received/round2/` (`received.zip` and `files/`) and writes
   `sealed/received/round2/MANIFEST.sha256` (sha256 of every file and of the
   zip) **before** any test runs; every later run checks it and refuses if
   anything changed. Nobody edits anything in `sealed/received/round2/`.
8. Then the mutant score on the merged chip:
   `python3 sealed/mutants2.py --round round2`, and the triage
   (`sealed/results/round2-triage.md`, one entry per failure).
9. Publish `sealed/received/round2/`, `sealed/results/round2*.md`, the kit
   hash, this prompt and the transcript.
