"""PIN_SET and PIN_CLR landing in the same clock as an engine pin write win
for their own bits and leave the engine's other bits alone.

SPEC: isa.md 3 Pin writes "a host write to `PIN_OUT`/`PIN_OE` wins over both";
      register map: PIN_SET "`PIN_OUT |= value`", PIN_CLR "`PIN_OUT &= ~value`".
      API.md 4a: write_at(t) lands at edge t; an engine pin write at edge t
      shows in `pins` of clock t.
CONFIDENCE: medium (PIN_SET/PIN_CLR read as host writes of PIN_OUT applied on top)
EXPECT: engine 0 writes pins 8,9 = 0,1 on every tick (CLKDIV 0: every edge).
        PIN_SET bit 8 at edge t: pin 8 is 1 in clock t only (the engine writes
        0 again at edge t+1): edges [(t,1),(t+1,0)]; pin 9 never moves.
        PIN_CLR bit 9 at edge u: edges of pin 9 [(u,0),(u+1,1)]; pin 8 has
        no edge then.
"""

E0 = 0x40


async def test(bench):
    prog = bench.assemble("loop: set pins, 2")
    await bench.load(0, prog.code)
    await bench.write(E0 + 0x1, prog.wrap_bottom << 4 | prog.wrap_top << 10)
    await bench.write(E0 + 0x2, 8 << 4)          # SET_BASE 8
    await bench.write(E0 + 0x3, 2 << 4)          # SET_COUNT 2
    await bench.start(1)
    await bench.clocks(20)
    rec = bench.record()
    t = bench.now + 500
    await bench.write_at(t, 0x66, 1 << 8)        # PIN_SET pin 8
    u = bench.now + 500
    await bench.write_at(u, 0x67, 1 << 9)        # PIN_CLR pin 9
    await bench.clocks(10)
    e8, e9 = rec.edges(8), rec.edges(9)
    assert e8 == [(t, 1), (t + 1, 0)], (t, e8)
    assert e9 == [(u, 0), (u + 1, 1)], (u, e9)
