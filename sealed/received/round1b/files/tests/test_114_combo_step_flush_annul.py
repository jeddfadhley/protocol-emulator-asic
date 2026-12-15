"""STEP plus FLUSH consumes a pending cancellation while emptying the FIFO.

SPEC: isa.md 4 and 2.5 "When one `CTRL` write asks for several pulses: restart wins over step (no
      tick runs), and a flush empties the FIFOs after the step's own FIFO operations." "A
      cancelled instruction completes as a no-op: a cancelled `wake` arms nothing, a cancelled
      `skip` cancels nothing, and a cancelled WAIT (or any other cancelled instruction) drops an
      armed WAKE condition."
CONFIDENCE: high
EXPECT: Disabled E0: STEP evaluates SKIP. STEP|FLUSH cancels PULL, advances PC to 2, leaves
        OSR=0, empties TX and brings TIME to 2. A third STEP runs SET Y,9.
"""


async def test(bench):
    program = bench.assemble("""
        skip xodd
        pull
        set y, 9
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.write(0x4f, 0xcafe)  # E0_FIFO
    await bench.write(0x40, 0x003f)  # E0_CLKDIV
    await bench.write(0x60, 0x0040)  # CTRL
    await bench.write(0x60, 0x0140)  # CTRL
    e0_status = (await bench.read(0x4d)) & 0x9fff
    assert e0_status == 0x0002, f"e0_status={e0_status:#06x}, expected 0x0002"
    e0_osr = await bench.read(0x4c)
    assert e0_osr == 0x0000, f"e0_osr={e0_osr:#06x}, expected 0x0000"
    e0_time = await bench.read(0x4e)
    assert e0_time == 0x0002, f"e0_time={e0_time:#06x}, expected 0x0002"
    await bench.write(0x60, 0x0040)  # CTRL
    e0_y = await bench.read(0x4a)
    assert e0_y == 0x0009, f"e0_y={e0_y:#06x}, expected 0x0009"
