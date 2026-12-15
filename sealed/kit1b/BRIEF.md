# Brief, round 1b: interactions and same-clock collisions in the PEMU chip

## Why this exists

PEMU is a small programmable protocol-emulator chip (two 16-bit engines,
FIFOs, packet RAM with DMA, an SPI host interface) taped out on Tiny Tapeout.
An AI model from another company (Anthropic's Claude) wrote both the chip and
its test suite, so a reasonable objection is: "the same author wrote the chip
and the tests, so the tests share the author's blind spots." Independent
tests written from the **public spec only** answer that objection. The
project runs them **unmodified** on the Python model and on the RTL
simulation, and publishes every result, pass or fail, with the files and
their sha256 hashes.

Your goal is to **find disagreements between the chip and its spec**. A test
that fails because the chip is wrong is the best outcome. A test that fails
because the spec is ambiguous is also valuable. Tests that only confirm the
obvious are worth less.

## What is different in this round

Round 1 was **open**: the tester chose what to probe. Round 1b is **guided**:
the project names the **coverage areas** it wants (below). The areas come
from the project's own review of where independent tests are thinnest, and
are stated as a coverage plan, the way a lead engineer would assign them.
They say *where* to look, never *what the chip does*: every expected value
must still come from the spec text alone, exactly as in round 1. Nothing
else is provided: no implementation, no results, no hints.

Two practical changes:

- **Aligned host access** (`API.md` section 4a, new). `bench.write_at(t,
  addr, value)` and `bench.read_at(t, addr)` land a host register access at
  an exact clock, with documented semantics on every backend. Most areas
  below are about two things happening in the same clock, which round 1's
  API could not express; now it can.
- **Up to 120 tests** (aim for 60 to 120).

The spec now ends with a section "Clarifications after an outside review
(2026-12-05)": 14 points an earlier spec-only review found ambiguous, now
stated. It is part of the normative text.

If you took part in an earlier round, do not resubmit earlier tests: this
round is for the areas below.

## What you have

| File | What |
|------|------|
| `spec/isa.md` | the normative spec: pins, engines, timing, ISA, encodings, DMA, host interface, register map, clarifications |
| `spec/programming.md` | the programmer's guide: assembler syntax, a worked example, tips |
| `API.md` | the exact `bench` interface your tests use. Read all of it, especially sections 2 (time), 4a (aligned access) and 5 (pin timeline) |
| `tools/pemu_asm.py` | the assembler (Python 3, standard library only): `python3 pemu_asm.py prog.pasm` prints the words. The same code is behind `bench.assemble()` |
| `examples/test_example_uart_tx_bit_time.py` | a worked example test in the required format |
| `examples/test_example_aligned_enable_time.py` | a worked example using `write_at`/`read_at` |

The spec mentions other files (`sw/pemu/model.py`, `sw/programs/*.pasm`,
`sw/tests/...`, `docs/new-protocols.md`, ...). They are deliberately **not**
provided.

## Rules (the same as round 1)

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
   with `tools/pemu_asm.py`, that the Python is valid, and that the clock
   arithmetic is right. You may write your own stand-in `bench` to check
   that your files run. Don't include it.
5. Tests follow API.md exactly: one `async def test(bench)` per file,
   standard library only, within the clock budget, measuring time between
   pin events, with the chip's own counters, or with aligned accesses
   (section 4a), never between ordinary host calls.
6. Your tests will not be edited. If one is wrong, it stays wrong in the
   published results, with our explanation next to it.
7. Ambiguities go to `NOTES.md` (quote, readings, which tests depend on
   which reading). Don't ask us to settle them.

## Coverage areas

Spread your tests over these eight areas, with at least five tests in each,
weighted to where you think a mistake is most likely. Within an area, prefer
the cases where two rules meet, where a value sits on a boundary, or where
the same rule is reached through a different path than the obvious one. For
each same-clock case, decide from the spec what must happen, then use
aligned access and the spec's tick timing (or a measured pin edge) so the
outcome is decided in one known clock, and check the state on both sides of
it (the bits that should change and the bits that should not).

1. **Host access in the same clock as engine or DMA activity.** Every
   register that both the host and the chip change: `PIN_OUT`, `PIN_SET`,
   `PIN_CLR` and `PIN_OE` against engine pin and direction writes
   (instruction, side-set, the other engine), including the bits the host
   write does not name; `FLAGS`, `FLAG_SET` and `FLAG_CLR` against engine
   `SET FLAG` and `WAIT flag` auto-clear, including flags the host write
   does not name; `RAM_ADDR` and `RAM_DATA` reads and writes against TX and
   RX DMA transfers (the word moved, the word the host reads or writes, and
   where `RAM_ADDR` and the channel's `ADDR`/`COUNT` end up); FIFO-port
   reads and writes against engine pushes and pulls and against DMA, at both
   the load and the commit edge of a read; `STATUS` write-1-to-clear against
   the engine raising the bit; `DMAn` writes against a transfer.
2. **Every condition through every instruction form that uses it.** All
   eight JMP conditions and all `skip`/`wake` condition codes and their
   negations, each reached through every form that evaluates it:
   `jmp`, `skip` + any instruction, and `wake` guarding a WAIT. Use the
   boundary values (equal, off by one, 0, 0xFFFF, threshold fields of 0
   meaning 16) and check that the forms agree with the spec and with each
   other.
3. **Differential pairs and direction writes.** `DIFF` with every
   `OUT_COUNT` that changes the picture (1, 2, wider, 16), at `OUT_BASE` 15,
   with value and direction writes from every path (`OUT`/`MOV`/`SET` to
   `PINS` and `PINDIRS`, side-set values and side-set pindirs), against the
   other engine and the host writing the pair pin, and with late writes.
4. **Late writes and the `PIN_LATE` flag through every write path.** What
   sets and clears each pin's late flag: `PIN_OUT`, `PIN_SET` and `PIN_CLR`
   (bits named and not named), every non-late engine value write (`MOV`,
   `OUT`, `SET`, side-set), the differential mirror, direction writes, and
   two writes meeting in one clock (engine vs engine, engine vs host). Check
   both the flag and the half-clock timing of the pads.
5. **DMA channel lengths, end conditions and slow or fast consumers.**
   `COUNT` 1, 2, 3, 4, 5 and around the FIFO depth, the exact clock the
   channel stops and what `DMAn`, the FIFO levels in `STATUS` and the RAM
   read then; `COUNT` 255 ring mode; both channels active; an engine that
   consumes or produces slower than, as fast as, and in bursts against the
   DMA; `ADDR` wrap at 128.
6. **Writing configuration while an engine runs.** `PROG` (`ORIGIN`,
   `WRAP_BOTTOM`, `WRAP_TOP`), `PINMAP`, `PINCFG`, `SHIFT`, `CLKDIV`,
   `TIMEOUT`, `TRAP`, `CRCPOLY`, `X`/`Y`/`CRC` written while the engine is
   running, stalled or in a delay: from which tick on the new value is used,
   what the instruction executing in that clock uses, and what is left
   unchanged. Where the spec does not say, say so in `NOTES.md` and test
   only what it does say.
7. **Wait timeouts.** Non-default `TIMEOUT` values with and without the `T`
   bit, `TIMEOUT` 0 and small values, every WAIT source with a timeout, the
   counter cleared by completion of any instruction, consecutive timed
   waits, `TRAP` relative to `ORIGIN`, `TIMED_OUT` against a clear in the
   same clock.
8. **Combinations of v4 features.** `skip` followed by `wake`, `skip`
   followed by a WAIT, `skip` followed by `skip`, `wake` followed by a WAIT
   with a timeout, `wake` with delays and side-set, cancelled instructions of
   every kind, and RESTART, STEP and FLUSH pulses arriving while any of
   these is pending.

Up to a fifth of your tests may go to anything else in the spec that you
think is still a likely place for a mistake.

## What to return

One zip file, `astra_tests_round1b.zip`, containing:

```
tests/test_<NNN>_<area>_<what>.py   one test per file, NNN = 001, 002, ...
INDEX.md                            a table, one row per test
NOTES.md                            spec ambiguities and anything else we should know
```

- `<area>` is one of: `host` (area 1), `cond` (2), `diff` (3), `late` (4),
  `dma` (5), `cfg` (6), `trap` (7), `combo` (8), or for the remaining fifth
  one of round 1's: `tick`, `sideset`, `wait`, `skip`, `wake`, `add`, `jmp`,
  `shift`, `fifo`, `ram`, `crc`, `pins`, `loopback`, `flags`, `restart`,
  `spi`, `regs`, `reset`, `asm`. `<what>` is a short snake_case
  description. Example: `test_007_host_pin_clr_vs_sideset.py`.
- Each file follows API.md section 1: docstring with the claim, `SPEC:`
  (quoted), `CONFIDENCE:`, `EXPECT:` (derivation), then `async def
  test(bench)`.
- `INDEX.md` columns: file, area (1-8 or other), claim (one line), spec
  section, confidence, what a failure would mean.
- `NOTES.md`: every place where the spec seemed ambiguous, contradictory, or
  under-specified, with the exact quote and the readings you see (and which
  tests depend on which reading); any API.md point that was unclear,
  especially in section 4a; anything you could not test with this API and
  why.

The results (per test: pass, fail, error or skip on each backend, with the
failure message) and the project's classification of every failure (chip
bug, spec ambiguity, or test misreading the spec, with the justification)
will be published next to your files.
