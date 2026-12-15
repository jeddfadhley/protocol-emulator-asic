"""Clearing RX_OVERFLOW at the failed PUSH edge preserves TX_OVERFLOW and the four older words.

SPEC: isa.md 4, STATUS and 3, PUSH / PULL "Write 1 to bits 12-14 to clear them; if the engine
      raises the same bit in that clock, the clear wins and the event is lost."
CONFIDENCE: high
EXPECT: Five host writes establish TX level 4 and TX_OVERFLOW. Four zero PUSHes fill RX. At t a
        nonblocking PUSH of BABE drops the word and clears ISR, while W1C masks the new
        RX_OVERFLOW. STATUS at park PC 8 is 4488 hex, Y=9 and the four queued words are all zero.
        GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1.
        The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        push
        push
        push
        push
        mov isr, x
        wait 0 gpio 11
        push noblock
        set y, 9
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0xbabe)  # E0_X
    await bench.write(0x4f, 0x0000)  # E0_FIFO
    await bench.write(0x4f, 0x0001)  # E0_FIFO
    await bench.write(0x4f, 0x0002)  # E0_FIFO
    await bench.write(0x4f, 0x0003)  # E0_FIFO
    await bench.write(0x4f, 0x0004)  # E0_FIFO
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 0, 0x4d, 0x2000)  # E0_STATUS
    await bench.clocks(5)
    e0_status = (await bench.read(0x4d)) & 0xffff
    assert e0_status == 0x4488, f"e0_status={e0_status:#06x}, expected 0x4488"
    e0_y = await bench.read(0x4a)
    assert e0_y == 0x0009, f"e0_y={e0_y:#06x}, expected 0x0009"
    e0_isr = await bench.read(0x4b)
    assert e0_isr == 0x0000, f"e0_isr={e0_isr:#06x}, expected 0x0000"
    e0_fifo = await bench.read(0x4f)
    assert e0_fifo == 0x0000, f"e0_fifo={e0_fifo:#06x}, expected 0x0000"
    e0_fifo = await bench.read(0x4f)
    assert e0_fifo == 0x0000, f"e0_fifo={e0_fifo:#06x}, expected 0x0000"
    e0_fifo = await bench.read(0x4f)
    assert e0_fifo == 0x0000, f"e0_fifo={e0_fifo:#06x}, expected 0x0000"
    e0_fifo = await bench.read(0x4f)
    assert e0_fifo == 0x0000, f"e0_fifo={e0_fifo:#06x}, expected 0x0000"
    drive.remove()
