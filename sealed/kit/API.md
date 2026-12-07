# Test interface (API) for sealed PEMU tests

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

The chip is specified by `spec/isa.md` (normative) and `spec/programming.md`
(guide). Register addresses, pin numbers and encodings all come from there.

---

## 1. File rules

- One test per file, named `test_<NN>_<area>_<what>.py` (see BRIEF.md).
- The first line of the module docstring states the claim. Then these fields,
  each starting at the left margin (continuation lines indented):
  - `SPEC:` the section and the exact sentence(s) the test checks, quoted.
  - `CONFIDENCE:` `high`, `medium` or `low`: how sure you are that the spec
    text means exactly what the test expects (not how likely the chip is
    to fail). A short reason in brackets for medium or low.
  - `EXPECT:` the expected values and how you derived them from the spec
    (tick counts, bit patterns, register values).
- Optional module constant `STRAP = 1`: hold `ui_in[7]` high during reset
  (isa.md 1, the reset strap). Default 0.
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

## 3. Reset state

Before `test` runs, the chip is reset (rst_n low for at least 10 clocks, with
`ui_in[7]` = `STRAP`, held for 2 clocks after release; the model
backend resets instantly), then possibly some idle clocks pass (how many is
unspecified). Every register has its
reset value from isa.md. Both engines are disabled, both instruction memories
are unspecified until loaded, and no host access has happened. The external
input drive (section 5) starts at `0xFFFF` (everything released / high).

## 4. Host access

| Call | Does |
|------|------|
| `await bench.write(addr, value)` | write a 16-bit register (`addr` 0x00-0x7F) |
| `v = await bench.read(addr)` | read a 16-bit register. A read of a FIFO port (0x4F, 0x5F) is a complete read: it pops the RX FIFO as the spec describes. |
| `await bench.write_burst(addr, values)` | one SPI transaction: command byte, then one word per value (isa.md 4 addressing rules). |
| `vs = await bench.read_burst(addr, n)` | one SPI read transaction of `n` words |
| `rx = await bench.spi(tx_bytes, bits=None)` | a raw SPI transaction (mode 0, SCK = clk/8): `CS_N` low, the bytes MSB first, `CS_N` high; returns the bytes sampled on MISO. With `bits`, the transaction ends (`SCK` low, then `CS_N` high) after that many bits: use it to cut a word short. |

`bench.spi` exists on the RTL and FPGA backends. On the model it raises
`Unsupported`, and the test is reported as SKIP on that backend (not a
failure). On the model, `write_burst`/`read_burst` are carried out as
separate accesses following the spec's address rule, so a burst-addressing
test only means something on RTL/FPGA; it still runs on the model.

Convenience calls, defined exactly as these register writes:

| Call | Exactly |
|------|---------|
| `prog = bench.assemble(source)` | assemble PEMU assembly text (the assembler in `tools/pemu_asm.py`, syntax in programming.md). Returns an object with `.code` (list of 16-bit words), `.wrap_bottom`, `.wrap_top`, `.side_count`, `.side_pindir`, `.trap`, `.labels` (dict name -> index). Raises an error for bad source. No host access. |
| `await bench.load(engine, words, origin=0)` | `write(0x70, 1 << engine)` (IMEM_SEL; `engine="both"` writes 3), then `write(origin + i, words[i])` for each word. `words` may be a list or the object from `assemble`. Nothing else: PROG, PINCFG, TRAP etc. are yours to write. |
| `await bench.start(mask, loopback=False)` | `write(0x60, mask \| loopback << 2 \| mask << 4)`: enable the engines in `mask` (bit 0 = engine 0, bit 1 = engine 1) and restart them. |
| `await bench.stop(loopback=False)` | `write(0x60, loopback << 2)`: disable both engines. |

Anything else (CLKDIV, PROG, PINMAP, PINCFG, SHIFT, TIMEOUT, TRAP, CRC,
X, Y, FLAGS, DMA, step, flush, ...) is done with `bench.write`, from the
register map in isa.md. Remember `PROG` holds `ORIGIN / 4`, `WRAP_BOTTOM`
and `WRAP_TOP`, and `PINCFG.SIDE_COUNT` must match the program's
`.side_set`.

You may also hand-encode instructions (isa.md 3) and pass raw words to
`bench.load`, or use `.word` in assembly. The assembler was written by the
same authors as the chip, so encoding cross-checks are in scope.

## 5. Pins

Pin numbering is isa.md section 1: pins 0-7 are `uio[0..7]`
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
  `MOSI` (isa.md 1). Do not use pins 12-14 as inputs (`IN_BASE`, `JMP_PIN`,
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
   `late` (isa.md 1, half-clock timing) change now.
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

Guaranteed on every backend: the reset state above; the timeline above;
register reads and writes as specified in isa.md; `bench.now` and the
`t` passed to callbacks count every clock; the same file, unmodified, runs
everywhere.

Not specified (so tests must not depend on it): how many clocks a host
access takes or where inside it the write lands; the clock number at which
`test` starts; instruction memory contents before you load them; the level
of pins 12-14 as inputs. Anything isa.md itself leaves open is also open
here: if your expected value depends on it, say so and lower the confidence.

## 7. Worked example

`examples/test_example_uart_tx_bit_time.py` (written from the spec only):

```python
"""UART TX from programming.md: every bit lasts exactly 8 ticks.

SPEC: programming.md "Worked example: UART transmitter": "One bit is 8 ticks";
      isa.md 2.1 "With CLKDIV = N, a tick happens every N+1 clocks" and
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
