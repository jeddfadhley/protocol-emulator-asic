# Prompt for Astra, round 1b (paste as-is, with kit1b.zip attached)

Attach `sealed/kit1b.zip` to the chat, then paste everything between the two
lines below. Do not add links to the project, its repository or its website.
Use a new chat if possible; if it is the round-1 chat, the prompt still
works (it asks for new tests only).

---

I've attached `kit1b.zip`. It contains the public specification of a small
chip called PEMU (`spec/isa.md` is the normative spec, `spec/programming.md`
the programmer's guide), a test interface (`API.md`), the chip's assembler
(`tools/pemu_asm.py`), two example tests, and your brief (`BRIEF.md`).

The chip and all of its existing tests were written by another company's AI
model. I want an independent check: you write tests **from the spec only**,
and I run them **unmodified** against the chip's Python model and its RTL
simulation and publish every result, pass or fail.

This is a **guided** round: `BRIEF.md` lists eight coverage areas, mostly
interactions and things happening in the same clock. They tell you where to
look, not what the chip does; every expected value must still come from the
spec text. `API.md` section 4a is new: `bench.write_at(t, ...)` and
`bench.read_at(t, ...)` place a host register access at an exact clock, so
you can make it meet an engine or DMA event in the same clock.

Please:

1. Read `BRIEF.md`, then `API.md` (all of it, especially sections 2, 4a and
   5), then both spec files in full, including the "Clarifications" section
   at the end of `isa.md`.
2. Write 60 to 120 tests over the eight areas in `BRIEF.md` (at least five
   per area; up to a fifth elsewhere), aiming to find places where the chip
   might not do what the spec says. Each test is one Python file in the
   format in `API.md` section 1, cites the exact spec sentence it checks,
   derives its expected values from the spec text (show the derivation,
   including the clock arithmetic for aligned accesses, in `EXPECT:`), and
   says how unambiguous the spec is on that point (`CONFIDENCE:`).
3. Check every assembly program with `tools/pemu_asm.py` and make sure every
   file is valid Python. You cannot run the chip; do not guess or tune
   values to what you think it does.
4. Return one zip, `astra_tests_round1b.zip`, with `tests/`, `INDEX.md` and
   `NOTES.md`, as `BRIEF.md` describes.

Rules: use only the files in the zip. Do not search the web for this chip or
its source code, and do not ask me for the implementation, the Python model or
the existing tests. If something in the spec or in `API.md` is ambiguous,
don't ask me to settle it: write down your reading, mark the test's
confidence accordingly, and list the ambiguity in `NOTES.md`. That is a
useful result in itself.

---

## If Astra asks questions mid-task

Same as round 1 (`PROMPT.md`): answer only from the kit's text ("isa.md
section X says ...", "API.md 4a says ..."). Do not explain the
implementation, do not confirm or deny what the chip does, do not name or
hint at specific bugs, mutants or earlier results, and do not share any file
outside the kit. If the question shows the spec or the API is unclear, reply
"please treat that as an ambiguity: pick a reading, mark the confidence, and
list it in NOTES.md", and keep a copy of the question for the results page.

## When the zip comes back

    python3 sealed/run.py ~/Downloads/astra_tests_round1b.zip --round round1b --kit kit1b

(read every file first, as `README.md` says). Then, for the comparison with
round 1, run the round-1b tests against the mutants:
`python3 sealed/mutants.py --round round1b`.
