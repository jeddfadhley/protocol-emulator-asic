"""v5: an instruction-memory write to an enabled engine costs it exactly one tick.

SPEC: v5.md 2.1: "If an `IMEM` write at edge t reaches the memory of an engine
      that is enabled ..., that engine does not tick at edge t + 1 ... and its
      clock divider holds its count"; "A write that reaches only disabled
      engines changes no engine's timing."
CONFIDENCE: high
EXPECT: CLKDIV 0. EN0 at edge w (no restart): ticks at w+1, w+2, ...
        (isa-v4.md clarification 2). A `TIME` read loaded at edge r sees the
        ticks at edges w+1 .. r-1 (API.md 4a), so TIME = r - w - 1 without
        writes. An IMEM write to engine 0 at edge w+500 removes the tick at
        w+501: TIME at r = w+1000 is 998. Then IMEM_SEL = engine 1 only
        (disabled): an IMEM write at f removes nothing, TIME at f+500 is
        f + 500 - w - 2.
"""

E0 = 0x40


async def test(bench):
    prog = bench.assemble("loop: jmp loop")
    await bench.load(0, prog.code)                     # IMEM_SEL = 1, IMEM_PAGE = 0
    await bench.write(E0 + 0x1, prog.prog_reg(0))
    w = bench.now + 500
    await bench.write_at(w, 0x60, 0b01)                # EN0, no restart
    await bench.write_at(w + 500, 0x20, 0x0000)        # IMEM word 32 (unused) of engine 0
    t1 = await bench.read_at(w + 1000, E0 + 0xE)
    assert t1 == 998, f"TIME = {t1}, expected 998 (one tick lost to the IMEM write)"
    await bench.write(0x70, 0b10)                      # IMEM_SEL: engine 1 only
    f = bench.now + 400
    await bench.write_at(f, 0x20, 0x0000)              # engine 1 is disabled
    t2 = await bench.read_at(f + 500, E0 + 0xE)
    assert t2 == f + 500 - w - 2, f"TIME = {t2}, expected {f + 500 - w - 2}"
