# Brief, round 2: the PEMU v5 additions

## Why this exists

PEMU is a small programmable protocol-emulator chip (16-bit engines, FIFOs,
packet RAM with DMA, an SPI host interface) for Tiny Tapeout. An AI model
from another company (Anthropic's Claude) wrote both the chip and its test
suite, so a reasonable objection is: "the same author wrote the chip and the
tests, so the tests share the author's blind spots." Independent tests
written from the **public spec only** answer that objection. The project
runs them **unmodified** on the Python model and on the RTL simulation, and
publishes every result, pass or fail, with the files and their sha256
hashes.

Your goal is to **find disagreements between the chip and its spec**. A test
that fails because the chip is wrong is the best outcome. A test that fails
because the spec is ambiguous is also valuable. Tests that only confirm the
obvious are worth less.

## What is different in this round

Earlier rounds tested the v4 chip. This round tests **v5**, which adds the
features in `spec/v5.md`. Everything in `spec/isa-v4.md` still holds on v5
except where `spec/v5.md` says otherwise; `spec/v5.md` governs where they
differ. **Test the v5 additions**: the coverage areas below. As in the
previous round, the areas say where to look, never what the chip does: every
expected value must come from the spec text alone.

<!-- stage:S2 -->
The chip you are testing has the 32-bit CRC (`spec/v5.md` 6).
<!-- /stage:S2 -->
<!-- stage:S3 -->
The chip you are testing has the multiply-accumulate unit (`spec/v5.md` 7).
<!-- /stage:S3 -->
<!-- stage:S4 -->
The chip you are testing has three engines (`spec/v5.md` 8).
<!-- /stage:S4 -->
<!-- stage:S5 -->
The chip you are testing has the receive line decoders (`spec/v5.md` 9).
<!-- /stage:S5 -->

Practical points:

- The test interface is round 1b's (`API.md`), including **aligned host
  access** (section 4a: `bench.write_at(t, ...)` and `bench.read_at(t, ...)`
  land a register access at an exact clock). Section 4b is new: `load`
  reaches engine 2 and the pages of the 512-word instruction memories, and
  `bench.require(...)` makes a test of an optional block report SKIP on a
  chip that lacks it. Start every test of an optional block (32-bit CRC,
  MAC, third engine, line decoders) with `await bench.require(...)`.
- Memory contents are **undefined at power-up** on v5 (`spec/v5.md` 2.1):
  write every instruction word and RAM word your test uses.
- **Up to 120 tests** (aim for 60 to 120).

If you took part in an earlier round, do not resubmit earlier tests.

## What you have

| File | What |
|------|------|
| `spec/v5.md` | the normative v5 additions: memories, pages, wide DMA, `BANK`, `FEATURES`, and each optional block; section 11 lists every v4 sentence that changes |
| `spec/isa-v4.md` | the normative v4 spec (pins, engines, timing, ISA, encodings, DMA, host interface, register map, clarifications) |
| `spec/programming-v4.md` | the v4 programmer's guide: assembler syntax, a worked example, tips |
| `API.md` | the exact `bench` interface your tests use. Read all of it, especially sections 2 (time), 3 (reset state), 4a (aligned access), 4b (v5) and 5 (pin timeline) |
| `tools/pemu_asm.py` | the v5 assembler (Python 3, standard library only): `python3 pemu_asm.py prog.pasm` prints the words. The same code is behind `bench.assemble()` |
| `examples/` | four worked example tests in the required format, two of them for v5 |

The spec mentions other files (`sw/pemu/model.py`, `sw/programs/*.pasm`,
`sw/tests/...`, ...). They are deliberately **not** provided.

## Rules (the same as earlier rounds)

1. Use **only** the files in this kit. Do not search for, ask for, or use
   the implementation (RTL, Python model, the project's tests, example
   programs, the project repository or its website), and do not look the
   project up online. If you come across any of it by accident, say so in
   `NOTES.md`.
2. Every expected value must come from the spec text, with the derivation
   written in the test's `EXPECT:` field (edge numbers, tick counts, bit
   patterns). Do not guess and do not "tune" a value to what you think the
   chip does. If the spec does not pin a value down, either test only what it
   does pin down, or write down your reading and mark the test
   `CONFIDENCE: low`.
3. Each test checks one claim and cites the sentence it checks, quoted, in
   `SPEC:`.
4. You cannot run the chip. Check what you can: that every program assembles
   with `tools/pemu_asm.py` (or is hand-encoded from the spec's encodings),
   that the Python is valid, and that the clock arithmetic is right. You may
   write your own stand-in `bench` to check that your files run. Don't
   include it.
5. Tests follow API.md exactly: one `async def test(bench)` per file,
   standard library only, within the clock budget, measuring time between
   pin events, with the chip's own counters, or with aligned accesses
   (section 4a), never between ordinary host calls.
6. Your tests will not be edited. If one is wrong, it stays wrong in the
   published results, with our explanation next to it.
7. Ambiguities go to `NOTES.md` (quote, readings, which tests depend on
   which reading). Don't ask us to settle them.

## Coverage areas

Spread your tests over the areas below that the chip has (at least five in
each), weighted to where you think a mistake is most likely. Within an area,
prefer the cases where two rules meet, where a value sits on a boundary, or
where the same rule is reached through a different path than the obvious
one. For each same-clock case, decide from the spec what must happen, then
use aligned access and the spec's tick timing (or a measured pin edge) so the
outcome is decided in one known clock, and check the state on both sides of
it (what should change and what should not).

1. **Memories** (`mem`). Instruction-memory pages through `IMEM_PAGE` and
   `IMEM_SEL` (every combination of engines), the clock an enabled engine
   loses to an `IMEM` write (with any `CLKDIV`, during a delay, a stall or a
   WAIT, with several engines selected, against `STEP` and restart), a
   program rewritten while it runs.
2. **Pages and the 9-bit PC** (`page`). `page` + every kind of jump (`jmp`
   with each condition taken and not taken, `out pc`, `mov pc`), the life of
   an armed page (delay, stall, skip before and after it, a trap, restart,
   two `page`s in a row), stepping from page to page and from 511 to 0, wrap
   points and `TRAP` in other pages, `ORIGIN` inside a page, `PCn` and the PC
   bits of `STATUS`.
3. **The single-port packet RAM** (`ram`). The order of the RAM's users at
   the same edge (host write, host read and its access one edge before the
   load, the DMA channels<!-- stage:S3 -->, the MAC<!-- /stage:S3 -->), the
   new TX DMA timing (the word in flight, the TX level, a host FIFO write at
   the edge a DMA word arrives), `RAM_ADDR` at 1,024.
4. **Wide DMA and the legacy view** (`wdma`). Both windows, `ADDR` wrap at
   128 and at 1,024, `COUNT` 0x7FF and large counts, the legacy read view,
   writes of one field during a transfer, switching windows, both (all)
   channels at once.
5. **`BANK`, `FEATURES` and the extension registers** (`bank`). Every
   combination of ENG and EXT, absent engines and registers, the FIFO ports
   with EXT, registers outside the banked ranges.
<!-- stage:S2 -->
6. **32-bit CRC and the sticky bits** (`crc32`). Both modes and widths
   below 32, `CRC_IN`/`CRC_OUT` paths, `swap` in each mode, `CRC_FCS`
   through every instruction that reads `CRC`, the Ethernet example, host
   access to `V`/`H`, and a write-1 clear of `TIMED_OUT`/`RX_OVERFLOW` at the
   edge the engine raises it.
<!-- /stage:S2 -->
<!-- stage:S3 -->
7. **The MAC unit** (`mac`). Every command and result with boundary
   operands (signs, `UA`/`UB`, `A8`/`B8`, odd and even `n`, `n` = 0, shifts
   and `CLAMP8` limits), the exact busy times and stalls (with `CLKDIV` > 0,
   delays, side-set while stalled), ownership and `EN`, a `MAC_CTRL` write
   during a command, RAM contention with the host and DMA.
<!-- /stage:S3 -->
<!-- stage:S4 -->
8. **The third engine** (`eng2`). `CTRL2` and `CTRL[10]` (enable, restart,
   step, flush, combinations), starting engines together, priority of pins,
   directions and flags between engines 1 and 2 and the host at the same
   edge, channel 2 against channels 0 and 1, engine 2's registers through
   `BANK`.
<!-- /stage:S4 -->
<!-- stage:S5 -->
9. **Line decoders** (`line`). Every `CODE` with clean and jittered input
   at the boundaries the spec defines (the mid-bit window, `SAMPLE`,
   `BITINC`), `INV`, `SYNC_FALL`, destuffing with and without `ONES`, stuff
   errors, code violations, SE0, `LINESTAT` and `LOCKED`, the exact clock at
   which an engine sees a delivered bit, engines that do not have the
   decoder enabled.
<!-- /stage:S5 -->

Up to a fifth of your tests may go to anything else in the spec that you
think is still a likely place for a mistake, including v4 behaviour that the
v5 changes could have broken (area `compat`).

## What to return

One zip file, `astra_tests_round2.zip`, containing:

```
tests/test_<NNN>_<area>_<what>.py   one test per file, NNN = 001, 002, ...
INDEX.md                            a table, one row per test
NOTES.md                            spec ambiguities and anything else we should know
```

- `<area>` is one of the codes in brackets above, or `compat`. `<what>` is a
  short snake_case description. Example: `test_007_page_skip_cancels_page.py`.
- Each file follows API.md section 1: docstring with the claim, `SPEC:`
  (quoted), `CONFIDENCE:`, `EXPECT:` (derivation), then `async def
  test(bench)`.
- `INDEX.md` columns: file, area, claim (one line), spec section, confidence,
  what a failure would mean.
- `NOTES.md`: every place where the spec seemed ambiguous, contradictory, or
  under-specified, with the exact quote and the readings you see (and which
  tests depend on which reading); any API.md point that was unclear; anything
  you could not test with this API and why.

The results (per test: pass, fail, error or skip on each backend, with the
failure message) and the project's classification of every failure (chip
bug, spec ambiguity, or test misreading the spec, with the justification)
will be published next to your files.
