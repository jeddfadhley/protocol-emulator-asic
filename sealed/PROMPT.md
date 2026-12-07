# Prompt for Astra (paste as-is, with kit.zip attached)

Attach `sealed/kit.zip` to the chat, then paste everything between the two
lines below. Do not add links to the project, its repository or its website.

---

I've attached `kit.zip`. It contains the public specification of a small chip
called PEMU (`spec/isa.md` is the normative spec, `spec/programming.md` the
programmer's guide), a test interface (`API.md`), the chip's assembler
(`tools/pemu_asm.py`), one example test, and your brief (`BRIEF.md`).

The chip and all of its existing tests were written by another company's AI
model. I want an independent check: you write tests **from the spec only**,
and I run them **unmodified** against the chip's Python model and its RTL
simulation and publish every result, pass or fail.

Please:

1. Read `BRIEF.md`, then `API.md`, then both spec files in full.
2. Write 30 to 60 tests whose aim is to find places where the chip might not
   do what the spec says: edge cases, exact timing, interactions between
   features. Each test is one Python file in the format in `API.md` section 1,
   cites the exact spec sentence it checks, derives its expected values from
   the spec text (show the derivation in `EXPECT:`), and says how
   unambiguous the spec is on that point (`CONFIDENCE:`).
3. Check every assembly program with `tools/pemu_asm.py` and make sure every
   file is valid Python. You cannot run the chip; do not guess or tune values
   to what you think it does.
4. Return one zip, `astra_tests_round1.zip`, with `tests/`, `INDEX.md` and
   `NOTES.md`, as `BRIEF.md` describes.

Rules: use only the files in the zip. Do not search the web for this chip or
its source code, and do not ask me for the implementation, the Python model or
the existing tests. If something in the spec is ambiguous, don't ask me to
settle it: write down your reading, mark the test's confidence accordingly,
and list the ambiguity in `NOTES.md`. That is a useful result in itself.

---

## If Astra asks questions mid-task

Answer only from the kit's text ("isa.md section X says ..."). Do not explain
the implementation, do not confirm or deny what the chip does, and do not
share any file outside the kit. If the question shows the spec is unclear,
reply "please treat that as an ambiguity: pick a reading, mark the
confidence, and list it in NOTES.md", and keep a copy of the question for the
results page.
