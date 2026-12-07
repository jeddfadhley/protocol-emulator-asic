# Brief: find where the PEMU chip may not match its spec

## Why this exists

PEMU is a small programmable protocol-emulator chip (two 16-bit engines,
FIFOs, packet RAM with DMA, an SPI host interface) taped out on Tiny Tapeout.
An AI model from another company (Anthropic's Claude) wrote both the chip and its
test suite, so a reasonable objection is: "the same author wrote the chip and
the tests, so the tests share the author's blind spots." You are the answer
to that objection. You write tests from the **public spec only**, without
ever seeing the implementation or the existing tests. The project runs your
tests **unmodified** on the Python model and on the RTL simulation, and
publishes every result, pass or fail, with your files and their sha256
hashes.

Your goal is to **find disagreements between the chip and its spec**. A test
that fails because the chip is wrong is the best outcome. A test that fails
because the spec is ambiguous is also valuable. Tests that only confirm the
obvious are worth less.

## What you have

| File | What |
|------|------|
| `spec/isa.md` | the normative spec: pins, engines, timing, ISA, encodings, DMA, host interface, register map |
| `spec/programming.md` | the programmer's guide: assembler syntax, a worked example, tips |
| `API.md` | the exact `bench` interface your tests use. Read all of it, especially sections 2 (time) and 5 (pin timeline) |
| `tools/pemu_asm.py` | the assembler (Python 3, standard library only): `python3 pemu_asm.py prog.pasm` prints the words. The same code is behind `bench.assemble()` |
| `examples/test_example_uart_tx_bit_time.py` | one worked example test in the required format |

The spec mentions other files (`sw/pemu/model.py`, `sw/programs/*.pasm`,
`docs/new-protocols.md`, ...). They are deliberately **not** provided.

## Rules

1. Use **only** the files in this kit. Do not search for, ask for, or use
   the implementation (RTL, Python model, the project's tests, example
   programs, the project repository or its website), and do not
   look the project up online. If you come across any of it by accident,
   say so in `NOTES.md`.
2. Every expected value must come from the spec text, with the derivation
   written in the test's `EXPECT:` field (tick counts, bit patterns). Do not
   guess and do not "tune" a value to what you think the chip does. If the
   spec does not pin a value down, either test only what it does pin down,
   or write down your reading and mark the test `CONFIDENCE: low`.
3. Each test checks one claim and cites the sentence it checks, quoted, in
   `SPEC:`.
4. You cannot run the chip. Check what you can: that every program assembles
   with `tools/pemu_asm.py`, that the Python is valid, and that tick
   arithmetic is right. You may write your own stand-in `bench` to check
   that your files run. Don't include it.
5. Tests follow API.md exactly: one `async def test(bench)` per file,
   standard library only, within the clock budget, measuring time between
   pin events or with the chip's own counters (never between host calls).
6. Your tests will not be edited. If one is wrong, it stays wrong in the
   published results, with our explanation next to it.

## What to probe

Aim for **30 to 60 tests**, spread over these areas, weighted to where you
think a mistake is most likely. Edge cases and exact timing are where bugs
hide.

- **Ticks and delays**: `1 + delay` ticks per instruction, `CLKDIV`
  (a tick every N+1 clocks), delay counting, `TIME` increments and what an
  instruction reading `TIME` sees, wrap (`WRAP_TOP`/`WRAP_BOTTOM`, free),
  `ORIGIN` relocation, PC wrap mod 64, both JMP opcodes (targets 0-31 and
  32-63), `OUT PC`/`MOV PC`.
- **Side-set**: written on evaluated and stalled ticks, not on delay ticks;
  `SIDE_COUNT` vs delay bits; `SIDE_PINDIR`; side-set beats the
  instruction's own pin write.
- **WAIT**: each source (gpio, pin, flag with auto-clear, edge, any-edge);
  the 2-flop input synchronizer latency; any-edge arming on the first
  evaluation; flag cleared only when pol = 1.
- **Timeouts and trap**: trap on evaluation `TIMEOUT + 1`, no delay,
  sticky `TIMED_OUT`, counter cleared when any instruction completes,
  `TIMEOUT` = 0, interaction with `wake` and `skip`.
- **skip / wake / add (v4)**: every condition code and its negation,
  cancelled instructions keep their ticks and side-set, a cancelled WAIT
  does not wait, skip followed by jmp timing, wake with the wait's own
  condition checked first, wake dropped on completion/trap/restart, add
  modulo 2^16, `TIME` measurement idiom.
- **Shift registers, autopush/autopull**: thresholds (0 means 16), shift
  directions, `OUT ISR` count, `MOV ISR`/`MOV OSR` counts, `PUSH iffull`,
  `PULL ifempty`, non-blocking push dropping data and setting
  `RX_OVERFLOW`, non-blocking pull giving `OSR = X`, stalls when FIFOs are
  full or empty.
- **FIFOs**: depth 4, levels in `STATUS`, TX overflow, popping an empty RX
  FIFO (reads 0), flush.
- **Packet RAM and DMA**: `RAM_ADDR` auto-increment and wrap at 128, TX and
  RX channels, `COUNT` 255 ring mode, channel priority, host-vs-DMA
  conflicts in the same clock, host write to `DMAn` winning, DMA
  throughput ("one word per 16 clocks or slower without ever stalling").
- **CRC unit**: left-justified Galois LFSR, `CRC_IN` on `IN src, 1` only,
  `CRC_OUT` on `OUT dst, 1` only, the listed polynomials with known check
  values you can compute by hand from the given formula.
- **Pins**: write priority (side-set > instruction; engine 1 > engine 0;
  host > both), `(b + k) mod 16` wrap, `SET_COUNT` 6 and 7 act as 5,
  `OUT_COUNT` 0 = 16, `PIN_SET`/`PIN_CLR`, `PIN_OE` reset, the reset strap
  (`STRAP = 1`), open-drain via `PIN_OE`.
- **Half-clock late writes**: `mov pins, src late` timing, `PIN_LATE` set
  and cleared (by which writes), side-set never late, DIFF copying the
  late flag.
- **DIFF pairs**: mirror of value and direction to `OUT_BASE + 1`, from any
  instruction or side-set, replacing other writes to that pin in the same
  tick.
- **Loopback**: pins 0-7 read `PIN_OE ? PIN_OUT : 1`, pins 8-15 read
  `PIN_OUT`, no synchronizer delay.
- **Event flags**: engine 0, then engine 1, then host order; `FLAG_SET` /
  `FLAG_CLR`; flags shared between engines.
- **Restart, step, flush, enable**: exactly what restart resets and keeps
  (X, Y, CRC, config, DMA kept), `STEP` runs one tick of a disabled engine,
  pulses acting on the clock after the write.
- **Host SPI interface** (needs `bench.spi`, skipped on the model):
  burst address increment, streaming ports not incrementing, read data
  starting right after the command byte, a cut-short FIFO read not popping,
  an empty FIFO reading 0, IMEM reads returning 0, `ID` and `VERSION`,
  write-only registers.
- **Register map details**: reset values, field positions, read-only and
  write-1-to-clear bits, `IMEM_SEL`.

You will likely find sentences that can be read two ways. Note them in
`NOTES.md` even if you don't write a test for them.

## What to return

One zip file, `astra_tests_round1.zip`, containing:

```
tests/test_<NN>_<area>_<what>.py   one test per file, NN = 01, 02, ...
INDEX.md                           a table, one row per test
NOTES.md                           spec ambiguities and anything else we should know
```

- `<area>` is one of: `tick`, `sideset`, `wait`, `trap`, `skip`, `wake`,
  `add`, `jmp`, `shift`, `fifo`, `dma`, `ram`, `crc`, `pins`, `late`, `diff`,
  `loopback`, `flags`, `restart`, `spi`, `regs`, `reset`, `asm`.
  `<what>` is a short snake_case description. Example:
  `test_07_trap_fires_on_timeout_plus_1.py`.
- Each file follows API.md section 1: docstring with the claim, `SPEC:`
  (quoted), `CONFIDENCE:`, `EXPECT:` (derivation), then `async def
  test(bench)`.
- `INDEX.md` columns: file, area, claim (one line), spec section,
  confidence, what a failure would mean.
- `NOTES.md`: every place where the spec seemed ambiguous, contradictory,
  or under-specified, with the exact quote and the readings you see;
  any API.md point that was unclear; anything you could not test with this
  API and why.

The results (per test: pass, fail, error or skip on each backend, with the
failure message) and the project's classification of every failure (chip
bug, spec ambiguity, or test misreading the spec, with the justification)
will be published next to your files.
