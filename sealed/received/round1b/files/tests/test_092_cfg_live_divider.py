"""An enabled toggling engine adopts the new seven-clock tick period.

SPEC: isa.md 2.1 "With `CLKDIV = N`, a tick happens every N+1 clocks."
CONFIDENCE: high
EXPECT: Old divider zero toggles every clock. New N=6 gives adjacent edges seven clocks apart.
        Ignore the phase at the write. The 66-clock interior observation window should contain at
        least eight edges.
"""


async def test(bench):
    program = bench.assemble("""
        set pins, 1
        set pins, 0
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x42, 0x0080)  # E0_PINMAP
    await bench.write(0x43, 0x0010)  # E0_PINCFG
    await bench.start(1)
    await bench.clocks(12)
    rec = bench.record()
    t = bench.now + 512
    await bench.write_at(t + 0, 0x40, 0x0006)  # E0_CLKDIV
    await bench.clocks(90)
    rec.stop()
    edges = [(clock, level) for clock, level in rec.edges(8) if t + 20 <= clock <= t + 85]
    assert len(edges) >= 8, f"too few edges: {edges!r}"
    gaps = [b[0] - a[0] for a, b in zip(edges, edges[1:])]
    assert all(gap == 7 for gap in gaps), f"edges after divider change: {edges!r}"
