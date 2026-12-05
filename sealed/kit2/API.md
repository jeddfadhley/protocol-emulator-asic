# Test interface (API) for sealed PEMU tests (round 2, PEMU v5)

Round 2 changes to this document, compared with round 1b: section 4b is new
(v5: engine 2, instruction-memory pages, `FEATURES` and `bench.require`);
`load`, `start` and `stop` in section 4a's table now cover v5 (engine 2,
pages); section 3 says what is undefined at power-up on v5. Everything else,
including the aligned access of section 4a and the pin timeline of section
5, is unchanged.

Every test is one Python file that defines one coroutine:

```python
async def test(bench):
    ...
```

The project runs each file unmodified on three backends: the
**Python model**, the **RTL** in a Verilog simulator (cocotb + Icarus,
with host access over the real SPI pins), and later an **FPGA** build. `bench`
is the only way to reach the chip, and it behaves the same on every backend,
except where this document says a detail is unspecified.

The chip is specified by `spec/v5.md` and `spec/isa-v4.md` (normative;
where they differ, `spec/v5.md` governs) and `spec/programming-v4.md`
(guide). Register addresses, pin numbers and encodings all come from there.

---

## 1. File rules

- One test per file, named `test_<NNN>_<area>_<what>.py` (see BRIEF.md).
- The first line of the module docstring states the claim. Then these fields,
  each starting at the left margin (continuation lines indented):
  - `SPEC:` the section and the exact sentence(s) the test checks, quoted.
  - `CONFIDENCE:` `high`, `medium` or `low`: how sure you are that the spec
    text means exactly what the test expects (not how likely the chip is
    to fail). A short reason in brackets for medium or low.
  - `EXPECT:` the expected values and how you derived them from the spec
    (tick counts, bit patterns, register values).
- Optional module constant `STRAP = 1`: hold `ui_in[7]` high during reset
  (isa-v4.md 1, the reset strap). Default 0.
- Standard library only. Do not import anything else, and do not read or
  write files, use the network, threads, `time.sleep` or wall-clock time.
  If you use `random`, use `random.Random(<fixed seed>)`.
- Fail with `assert` and a message that shows the measured values. Any
  other exception counts as an ERROR, not a FAIL.
- Clock budget: aim for under 20,000 clocks per test (the RTL simulation
  runs about 1,000 clocks per second). Hard limit 200,000 clocks; past it
  the test ERRORs.

## 2. Time

- The chip clock is **50 MHz**: one clock = 20 ns. All times in this API are
  in clocks.
- Clocks are numbered from 0. Clock `t` is the period from rising edge `t` to
  rising edge `t + 1`.
- `bench.now`: the number of clocks completed so far. It is also the index of
  the next clock that callbacks will see.
- `await bench.clocks(n)`: let `n` clocks pass, with no host access.
- `await bench.wait_until(cond, limit=100_000)`: check `cond()` (no
  arguments), then let one clock pass, repeatedly, until it is true. Raises
  `TimeoutError` after `limit` clocks.

**Host accesses take time, and how much is unspecified.** A register access
lasts from about 3 clocks (model) to a few hundred (RTL over SPI at clk/8)
or many thousands (FPGA driven over USB). The engines keep running
during an access. Guaranteed: accesses happen in program order; when an
`await bench.write(...)` returns, the write and any effect that the spec
says acts "on the clock after the write" have happened; a read returns a
value sampled during that access. **Not guaranteed:** the clock number at
which a write lands, or how many clocks pass between two accesses.
So measure timing between pin events (with callbacks or a recorder) or with
the chip's own counters (`TIME`, `X`, ...), never between host calls.

The exception is **aligned access** (section 4a): `bench.write_at(t, ...)`
and `bench.read_at(t, ...)` land at a clock you choose, so you can make a host
access meet an engine or DMA event in exactly the same clock.

## 3. Reset state

Before `test` runs, the chip is reset (rst_n low for at least 10 clocks, with
`ui_in[7]` = `STRAP`, held for 2 clocks after release; the model
backend resets instantly), then possibly some idle clocks pass (how many is
unspecified). Every register has its
reset value from the spec. Every engine is disabled, and no host access has
happened. The instruction memories and the packet RAM are **unspecified**
until written (spec/v5.md 2.1: undefined at power-up, not cleared by reset):
a backend may start them at zero or at anything else, so write every word
your test uses. The external input drive (section 5) starts at `0xFFFF`
(everything released / high).

## 4. Host access

| Call | Does |
|------|------|
| `await bench.write(addr, value)` | write a 16-bit register (`addr` 0x00-0x7F) |
| `v = await bench.read(addr)` | read a 16-bit register. A read of a FIFO port (0x4F, 0x5F) is a complete read: it pops the RX FIFO as the spec describes. |
| `await bench.write_burst(addr, values)` | one SPI transaction: command byte, then one word per value (isa-v4.md 4 addressing rules). |
| `vs = await bench.read_burst(addr, n)` | one SPI read transaction of `n` words |
| `rx = await bench.spi(tx_bytes, bits=None)` | a raw SPI transaction (mode 0, SCK = clk/8): `CS_N` low, the bytes MSB first, `CS_N` high; returns the bytes sampled on MISO. With `bits`, the transaction ends (`SCK` low, then `CS_N` high) after that many bits: use it to cut a word short. |

`bench.spi` exists on the RTL and FPGA backends. On the model it raises
`Unsupported`, and the test is reported as SKIP on that backend (not a
failure). On the model, `write_burst`/`read_burst` are carried out as
separate accesses following the spec's address rule, so a burst-addressing
test only means something on RTL/FPGA; it still runs on the model.

## 4a. Aligned host access (new in round 1b)

| Call | Does |
|------|------|
| `await bench.write_at(t, addr, value)` | one host register write that takes effect at **rising edge `t`** |
| `v = await bench.read_at(t, addr)` | one host register read whose word is **loaded at rising edge `t`** |

`t` is an absolute clock number, the same numbering as `bench.now` and the
`t` passed to callbacks (section 2: clock `t` runs from rising edge `t` to
rising edge `t + 1`).

**Write.** `write_at(t, addr, value)` is exactly one ordinary host write
(section 4) whose register update happens at rising edge `t`. In isa-v4.md's
words, it is "a write at clock edge `t`" (for example isa-v4.md 2.1, "if `EN`
is set by a write at clock edge w"). So:

- the register holds the new value from clock `t` on; a pin it changes
  shows the new level in `pins` (both halves) of clock `t`;
- a `CTRL` pulse it carries (RESTART, STEP, FLUSH) acts at edge `t + 1`
  ("on the clock after the write");
- "in the same clock" in isa-v4.md (pin write priority, event flag order, the
  DMA conditions in 3a, a `DMAn` write during a transfer, a `STATUS`
  write-1-to-clear while the engine raises the bit) means: the other update
  also happens at edge `t`. An engine instruction evaluated on the tick at
  edge `t` writes its (non-late) pins so that they show in `pins` of clock
  `t` too; a DMA transfer at edge `t` moves its word at edge `t`.

**Read.** `read_at(t, addr)` is exactly one ordinary host read (section 4)
whose word is loaded at rising edge `t`:

- it returns the register's value **from just before edge `t`**: it
  includes every change made at edges up to `t - 1` and none made at edge
  `t` (the same state that `pins` of clock `t - 1` shows);
- edge `t` is when "the word started" (isa-v4.md 4) and when the host is
  "loading a read of `RAM_DATA`" (isa-v4.md 3a);
- the word **commits** ("the 16th bit of the word has been clocked",
  isa-v4.md 4) at **edge `t + 124`**: a FIFO-port read pops there (if it
  pops), a `RAM_DATA` read increments `RAM_ADDR` there, and that is the clock
  in which the host is "committing a read of that FIFO port" (isa-v4.md 3a);
- the SPI interface then loads once more at **edge `t + 128`**, for a next
  word of the same transaction that is never clocked out (`CS_N` rises
  first). That load returns nothing to you and never pops or increments,
  but it is a second "word started" for a FIFO port and a second
  "loading a read of `RAM_DATA`" for 3a.

Nothing else of the access reaches the chip's registers: a write has exactly
one bus event (edge `t`); a read has exactly three (edges `t`, `t + 124`,
`t + 128`). **v5:** a read of `RAM_DATA` also takes the packet RAM one
edge before each of its two loads, at edges `t - 1` and `t + 127`
(spec/v5.md 2.2): no DMA transfer and no MAC access uses the RAM at those
two edges. Reads of other registers do not touch the RAM.

**Rules.**

- `t` must be at least `bench.now + 400` when you call; otherwise the call
  raises `ValueError` (your test then ERRORs) and nothing reaches the chip.
  Compute `t` from `bench.now` or from a clock you measured (a pin edge, a
  previous `write_at`), never from a guess about how long a call takes.
- The call returns once the access is complete, some clocks after `t`
  (unspecified: on the model 2 to 3 clocks after `t` for a write and about
  130 for a read; on the RTL about 10 and 135). Recorders and `on_clock`
  callbacks keep running throughout, and the engines keep running.
- Accesses never overlap: the next access of any kind starts after the call
  returns. So two aligned accesses are at least 400 clocks apart.
- Bursts and raw SPI cannot be aligned. Ordinary `write`/`read` are
  unchanged and can be mixed freely with aligned ones.
- `write_at`/`read_at` exist on the model and the RTL, with the identical
  clock-exact behaviour above. They work for every register, including the
  v5 ones (an aligned `IMEM` write lands at edge `t` like any other write;
  spec/v5.md 2.1 says what it does to an enabled engine). A backend that cannot align (possibly the
  later FPGA build) raises `Unsupported`, and the test is reported as SKIP
  there.

**Finding the engine's clocks.** Two ways that need no guessing:
(1) start the engine with an aligned write and use isa-v4.md 2.1: after
`write_at(w, 0x60, EN)` from disabled, ticks fall at edges `w + 1 + N`,
`w + 1 + N + (N+1)`, ...; with a RESTART pulse in the same write, at
`w + 1 + (N+1)`, `w + 1 + 2(N+1)`, ... (N = `CLKDIV`); (2) record a pin the
engine writes and read the clock of its edge from `rec.edges()`, then plan
`t` from it (a program with a fixed period repeats at known clocks).

Convenience calls, defined exactly as these register writes:

| Call | Exactly |
|------|---------|
| `prog = bench.assemble(source)` | assemble PEMU assembly text (the assembler in `tools/pemu_asm.py`, syntax in programming-v4.md and spec/v5.md 12). Returns an object with `.code` (list of 16-bit words), `.wrap_bottom`, `.wrap_top` (0-511), `.side_count`, `.side_pindir`, `.trap`, `.labels` (dict name -> index), and the methods `.prog_reg(origin)` and `.trap_reg()` (the `PROG` and `TRAP` values, including the wrap points' page bits). Raises an error for bad source. No host access. |
| `await bench.load(engine, words, origin=0)` | `write(0x70, sel)` (IMEM_SEL: engine 0, 1, 2 -> 1, 2, 4; `"both"` -> 3; `"all"` -> 7), then for each word i at address a = origin + i (a < 512): `write(0x71, a >> 6)` (IMEM_PAGE) before the first word and whenever `a >> 6` changes, and `write(a & 0x3F, words[i])`. `words` may be a list or the object from `assemble`. Nothing else: PROG, PINCFG, TRAP, BANK etc. are yours to write. `IMEM_PAGE` is left at the last page written. |
| `await bench.start(mask, loopback=False)` | `write(0x60, m \| loopback << 2 \| m << 4 \| b2 << 10)` with m = mask & 3 and b2 = bit 2 of mask: enable the engines 0/1 in `mask` and restart every engine in `mask` (RESTART2 for engine 2). Then, only if bit 2 of `mask` is set: `write(0x79, 1 \| 1 << 4)` (CTRL2: EN2 and RESTART2). So engine 2 starts later than engines 0/1 (how much later is unspecified, section 2); to start engines in the same clock, see spec/v5.md 8 and write `CTRL`/`CTRL2` yourself. |
| `await bench.stop(loopback=False)` | `write(0x60, loopback << 2)`, then `write(0x79, 0)`: disable every engine. |

Anything else (CLKDIV, PROG, PINMAP, PINCFG, SHIFT, TIMEOUT, TRAP, CRC,
X, Y, FLAGS, DMA, BANK, MAC_CTRL, step, flush, ...) is done with
`bench.write`, from the register maps in the spec. Remember `PROG` holds
`ORIGIN / 4` and the low 6 bits of `WRAP_BOTTOM` and `WRAP_TOP`, `TRAP` their
page bits (spec/v5.md 3), and `PINCFG.SIDE_COUNT` must match the program's
`.side_set`. Engine 2's registers are reached with `BANK.ENG` = 1 (spec/v5.md
5 and 8); set `BANK` back to 0 when you are done with them.

## 4b. v5 features (new in round 2)

The chip says which optional blocks it has in `FEATURES` (0x7D, spec/v5.md
1). The project runs your tests on the merged v5 chip, whose blocks are
listed in `BRIEF.md`; to keep a test meaningful on any v5 build, start each
test of an optional block with `bench.require`:

| Call | Exactly |
|------|---------|
| `f = await bench.features()` | one `read(0x7D)`, decoded: a dict with `"crc32"`, `"mac"`, `"line"` (bools), `"engines"` (int), `"ram_words"` (int), `"raw"` (the word). |
| `await bench.require(*names)` | one `read(0x7D)`; if any named block is missing, the test stops there and is reported as **SKIP** (not a failure). Names: `"crc32"`, `"mac"`, `"line"`, `"engine2"` (3 or more engines). Returns the dict of `features()`. |

Tests of the always-present v5 changes (memories, pages, wide DMA, `BANK`,
`VERSION`, `FEATURES` itself) need no `require`.

Things this API does **not** give you on v5, on purpose: there is no call
that reads the instruction memory or the packet RAM except through the
registers the spec defines (`RAM_DATA`), and no call that presets memory
contents. Use the host registers, exactly as a real host would.

You may also hand-encode instructions (isa-v4.md 3) and pass raw words to
`bench.load`, or use `.word` in assembly. The assembler was written by the
same authors as the chip, so encoding cross-checks are in scope.

## 5. Pins

Pin numbering is isa-v4.md section 1: pins 0-7 are `uio[0..7]`
(bidirectional), pins 8-14 are outputs `uo_out[0..6]` and inputs
`ui_in[0..6]`, pin 15 is input `ui_in[7]` only.

**Observed pin word** (`pins`, 16 bits), as a logic analyser on the board
would see it:

- bits 0-7: the level on the `uio` wire. If the chip drives it (`PIN_OE` = 1),
  the chip's value, but an external pull-low (below) wins (open-drain
  wired-AND). If neither drives, a pull-up makes it 1.
- bits 8-14: the chip's output `uo_out[i - 8]` (always driven).
- bit 15: the level on `ui_in[7]` (your drive, bit 15).

**External drive word** (`ext`, 16 bits), what the outside world does:

- bits 0-7: 0 = an external device pulls this `uio` wire low; 1 = released.
  (You cannot drive a `uio` wire high against the chip driving it low.)
- bits 8-15: the level on `ui_in[i - 8]`, which is the input of pin `i`.
- bits 12-14 are ignored: `ui_in[4..6]` are the host SPI `CS_N`, `SCK`,
  `MOSI` (isa-v4.md 1). Do not use pins 12-14 as inputs (`IN_BASE`, `JMP_PIN`,
  `wait gpio`, ...): during host access they carry SPI traffic, and when
  idle their level is unspecified. Mask them out of `PIN_IN` and `in pins`.
- pins 8-14 have separate input and output pads: what the chip outputs on
  pin 8 is NOT what it reads as pin 8's input (except in loopback mode).

| Call | Does |
|------|------|
| `bench.pins` | the observed pin word of the most recent clock |
| `bench.set_inputs(ext)` | set a constant external drive (default `0xFFFF`) |
| `h = bench.on_clock(fn)` | call `fn(t, pins)` once per clock, from the next clock on. If it returns an int, that is the external drive word for this clock (several callbacks and `set_inputs` combine by AND: any 0 wins). Returning `None` means "release" (`0xFFFF`). `h.remove()` stops it. Keep callbacks fast and free of host calls (they cannot `await`). |
| `rec = bench.record(half=False)` | from the next clock on, append `(t, pins)` to `rec.samples` every clock. With `half=True`, append `(t, first_half, second_half)`. `rec.stop()` stops recording. |
| `rec.edges(pin)` | `[(t, level), ...]` for every change of `pin` between consecutive samples. With `half=True`, a change that appears in the second half of clock `t` is reported at `t + 0.5`. |

**Exact per-clock timeline** (identical on every backend):

1. Rising edge `t`: the chip's registers update (engines tick, host writes
   land, ...). Outputs written on this edge change now.
2. A few ns later the bench samples the pads: `first_half`.
3. Falling edge in the middle of clock `t`: pins whose last write was
   `late` (isa-v4.md 1, half-clock timing) change now.
4. A few ns later the bench samples the pads again: this is `pins` for
   clock `t` (`second_half`), and then calls every `on_clock` callback with
   `(t, pins)`.
5. The external drive returned for clock `t` is applied immediately (still
   in the second half of clock `t`), so the chip's input flops capture it
   first at rising edge `t + 1`.

For a pin with no late write, `first_half == second_half`. An external
change you return at clock `t` and an output the chip writes at rising
edge `t + 1` are one clock apart in this timeline.

## 6. What is guaranteed, what is not

Guaranteed on every backend: the reset state above (with memory contents
unspecified); the timeline above;
the clock-exact landing of `write_at`/`read_at` (section 4a) where they are
available;
register reads and writes as specified in the spec; `bench.now` and the
`t` passed to callbacks count every clock; the same file, unmodified, runs
everywhere.

Not specified (so tests must not depend on it): how many clocks an ordinary
host access takes or where inside it the write lands (aligned accesses,
section 4a, are the exception); the clock number at which
`test` starts; instruction memory and packet RAM contents before you write
them; the level of pins 12-14 as inputs (an engine's line decoder, spec/v5.md
9, replaces that engine's view of them: that is the one way to use pins
12-14 in an engine). Anything the spec itself leaves open is also open here:
if your expected value depends on it, say so and lower the confidence.

## 7. Worked example

`examples/test_example_uart_tx_bit_time.py` (written from the spec only):

```python
"""UART TX from programming.md: every bit lasts exactly 8 ticks.

SPEC: programming.md "Worked example: UART transmitter": "One bit is 8 ticks";
      isa-v4.md 2.1 "With CLKDIV = N, a tick happens every N+1 clocks" and
      "every instruction takes exactly 1 + delay ticks".
CONFIDENCE: high
EXPECT: with CLKDIV = 3 a bit is 8 * 4 = 32 clocks; sending 0x55 LSB first
        (start 0, data 1 0 1 0 1 0 1 0, stop 1) gives 10 edges on the TX pin,
        exactly 32 clocks apart, alternating 0, 1, 0, ... and ending at 1.
"""

UART_TX = """
.wrap_target
    pull                    ; wait for a byte (line idles high)
    set pins, 0      [7]    ; start bit: 1 + 7 = 8 ticks
bitloop:
    out pins, 1             ; 1 tick
    jmp x--, bitloop [6]    ; 7 ticks -> 8 per data bit
    set pins, 1      [5]    ; stop bit: 6 ticks here ...
    set x, 7                ; ... + 1 here + 1 for the next pull = 8
.wrap
"""

TX = 8           # pin 8 = uo_out[0], always driven
E0 = 0x40        # engine 0 register block


async def test(bench):
    prog = bench.assemble(UART_TX)
    await bench.load(0, prog.code)
    await bench.write(E0 + 0x0, 3)                                      # CLKDIV: tick every 4 clocks
    await bench.write(E0 + 0x1, prog.wrap_bottom << 4 | prog.wrap_top << 10)  # PROG, ORIGIN 0
    await bench.write(E0 + 0x2, TX | TX << 4)                           # PINMAP: OUT_BASE, SET_BASE
    await bench.write(E0 + 0x3, 1 | 1 << 4)                             # PINCFG: OUT_COUNT 1, SET_COUNT 1
    await bench.write(E0 + 0x4, 1 << 1)                                 # SHIFT: OUT_RIGHT (LSB first)
    await bench.write(E0 + 0x9, 7)                                      # X = 7
    await bench.write(0x66, 1 << TX)                                    # PIN_SET: idle high
    await bench.start(0b01)

    rec = bench.record()
    await bench.write(E0 + 0xF, 0x55)                                   # push one byte
    await bench.wait_until(lambda: len(rec.edges(TX)) >= 10, limit=2000)
    await bench.clocks(40)
    edges = rec.edges(TX)

    assert len(edges) == 10, f"expected 10 edges, got {edges}"
    assert [lv for _, lv in edges] == [0, 1] * 5, edges
    t0 = edges[0][0]
    gaps = [t - t0 for t, _ in edges]
    assert gaps == [32 * k for k in range(10)], f"edge times relative to start bit: {gaps}"
```

Note how it measures only between pin edges (section 2), and derives every
number from the spec. A test that drives inputs uses `bench.on_clock`:

```python
    def device(t, pins):
        # pull pin 0 low from clock T on; release it otherwise
        return 0xFFFE if t >= T else 0xFFFF
    bench.on_clock(device)
```

`examples/test_example_far_jump.py` (v5) uses `page`/`ljmp` and `PC0`, and
`examples/test_example_imem_write_costs_a_clock.py` (v5) uses aligned access
on the instruction memory; read both. `examples/test_example_aligned_enable_time.py`
uses aligned access to check the tick phase after `EN` and the `TIME` read
rule exactly:

```python
E0 = 0x40


async def test(bench):
    prog = bench.assemble("loop: jmp loop")
    await bench.load(0, prog.code)
    await bench.write(E0 + 0x1, prog.wrap_bottom << 4 | prog.wrap_top << 10)
    w = bench.now + 500
    await bench.write_at(w, 0x60, 0b01)            # EN0 at edge w, no restart pulse
    t1 = await bench.read_at(w + 1000, E0 + 0xE)   # TIME, loaded at edge w + 1000
    t2 = await bench.read_at(w + 1777, E0 + 0xE)
    assert (t1, t2) == (999, 1776), (t1, t2)
```

(CLKDIV 0: ticks at edges w+1, w+2, ...; a read loaded at edge r sees the
ticks at edges w+1 .. r-1, so `TIME` = r - w - 1.)
