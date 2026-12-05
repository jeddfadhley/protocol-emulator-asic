"""An aligned write of CTRL.EN at edge w and an aligned read of TIME at edge r
give TIME = r - w - 1 (CLKDIV = 0).

SPEC: isa-v4.md 2.1 "The divider is held at 0 while the engine is disabled, so if
      `EN` is set by a write at clock edge w, ticks fall at edges w + 1 + N,
      w + 1 + N + (N+1), ..."; "`TIME` increments on every tick."
      API.md 4a: write_at(t) is a write at clock edge t; read_at(t) returns the
      value from just before edge t.
CONFIDENCE: high
EXPECT: N = 0, so ticks fall at edges w+1, w+2, ... The read at edge r sees the
        ticks at edges w+1 .. r-1 (not the one at edge r): r - w - 1 of them.
        With r = w + 1000: TIME = 999. A second read 777 clocks later: 1776.
"""

E0 = 0x40


async def test(bench):
    prog = bench.assemble("loop: jmp loop")
    await bench.load(0, prog.code)
    await bench.write(E0 + 0x1, prog.wrap_bottom << 4 | prog.wrap_top << 10)
    w = bench.now + 500
    await bench.write_at(w, 0x60, 0b01)            # EN0, no restart pulse
    t1 = await bench.read_at(w + 1000, E0 + 0xE)   # TIME
    t2 = await bench.read_at(w + 1777, E0 + 0xE)
    assert (t1, t2) == (999, 1776), (t1, t2)
