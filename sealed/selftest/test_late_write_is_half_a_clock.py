"""`mov pins, x late` changes the pad half a clock later; a normal write next
tick ends it: a pulse exactly half a clock wide.

SPEC: isa.md 1 "Half-clock timing. `mov pins, src late` ... writes the pins like
      `mov pins, src`, but the pads change half a clock later, on the falling
      clock edge." and "Any other value write, by an engine or the host, clears
      that [PIN_LATE]".
CONFIDENCE: high
EXPECT: CLKDIV = 0, X = 1, OUT_BASE = 8, OUT_COUNT = 1. Pin 8 rises in the
        second half of some clock k and falls at the start of clock k+1 (the
        next tick's normal write). PIN_LATE (0x6F) reads 0 at the end.
"""

PROG = """
    mov pins, x late
    mov pins, null
hang:
    jmp hang
"""

E0, PIN = 0x40, 8


async def test(bench):
    p = bench.assemble(PROG)
    await bench.load(0, p.code)
    await bench.write(E0 + 0x1, p.wrap_bottom << 4 | p.wrap_top << 10)
    await bench.write(E0 + 0x2, PIN)            # OUT_BASE = 8
    await bench.write(E0 + 0x3, 1)              # OUT_COUNT = 1
    await bench.write(E0 + 0x9, 1)              # X = 1
    rec = bench.record(half=True)
    await bench.start(1)
    await bench.wait_until(lambda: len(rec.edges(PIN)) >= 2, limit=5000)
    await bench.clocks(5)
    e = rec.edges(PIN)
    assert len(e) == 2, e
    (t1, l1), (t2, l2) = e
    assert (l1, l2) == (1, 0), e
    assert t1 % 1 == 0.5, f"rise not at a falling clock edge: {e}"
    assert t2 - t1 == 0.5, f"pulse width {t2 - t1} clocks, expected 0.5: {e}"
    assert await bench.read(0x6F) & (1 << PIN) == 0
