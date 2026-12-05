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
