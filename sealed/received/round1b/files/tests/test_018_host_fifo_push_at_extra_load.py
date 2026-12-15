"""An empty host FIFO read preserves a PUSH at its extra load edge.

SPEC: isa.md 4 "A read of a FIFO port pops the RX FIFO only when the 16th bit of the word has
      been clocked, and only if the FIFO held data when the word started."
CONFIDENCE: high
EXPECT: RX is empty before load r. PUSH deposits BABE at r+128. No pop is authorised for the
        loaded word. The speculative next load cannot commit. Level one and a subsequent read of
        BABE identify the surviving word. GPIO11 goes low after edge t-4, is captured at t-3 and
        satisfies the gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        mov isr, x
        wait 0 gpio 11
        push
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0xbabe)  # E0_X
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    r = bench.now + 512
    t = r + 128
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    loaded = await bench.read_at(r, 0x4f)
    assert loaded == 0x0000, f"loaded={loaded:#06x}, expected 0x0000"
    await bench.clocks(6)
    e0_status = (await bench.read(0x4d)) & 0x0700
    assert e0_status == 0x0100, f"e0_status={e0_status:#06x}, expected 0x0100"
    e0_fifo = await bench.read(0x4f)
    assert e0_fifo == 0xbabe, f"e0_fifo={e0_fifo:#06x}, expected 0xbabe"
    e0_status = (await bench.read(0x4d)) & 0x0700
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    drive.remove()
