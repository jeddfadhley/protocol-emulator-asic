"""E0_FIFO collides with the first eligible TX DMA edge.

SPEC: isa.md 3a "A transfer happens when the TX FIFO held fewer than 4 words at the start of the
      clock, the host is not writing that engine's FIFO port, and the host is not loading a read
      of `RAM_DATA` in the same clock (the RAM has one read port)."
CONFIDENCE: high
EXPECT: TX starts full with 11,22,33,44 (hex). PULL at t opens a slot. At t+1 the host FIFO write
        takes it. Later pulls expose BABE before deferred CAFE. The DMA register ends at 0x7f,
        count zero. Host RAM_ADDR ends at 7. Echoing and draining the tail empties both FIFOs.
        GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1.
        The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        pull
        nop [3]
        pull
        pull
        pull
        pull
        mov isr, osr
        push
        pull
        mov isr, osr
        push

        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x68, 0x007e)  # RAM_ADDR
    await bench.write(0x69, 0xcafe)  # RAM_DATA
    await bench.write(0x68, 0x0007)  # RAM_ADDR
    await bench.write(0x4f, 0x0011)  # E0_FIFO
    await bench.write(0x4f, 0x0022)  # E0_FIFO
    await bench.write(0x4f, 0x0033)  # E0_FIFO
    await bench.write(0x4f, 0x0044)  # E0_FIFO
    await bench.write(0x6a, 0x00fe)  # DMA0
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 1, 0x4f, 0xbabe)  # E0_FIFO
    await bench.clocks(24)
    dma0 = await bench.read(0x6a)
    assert dma0 == 0x007f, f"dma0={dma0:#06x}, expected 0x007f"
    ram_addr = await bench.read(0x68)
    assert ram_addr == 0x0007, f"ram_addr={ram_addr:#06x}, expected 0x0007"
    e0_fifo = await bench.read(0x4f)
    assert e0_fifo == 0xbabe, f"e0_fifo={e0_fifo:#06x}, expected 0xbabe"
    e0_fifo = await bench.read(0x4f)
    assert e0_fifo == 0xcafe, f"e0_fifo={e0_fifo:#06x}, expected 0xcafe"
    e0_status = (await bench.read(0x4d)) & 0x07e0
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    drive.remove()
