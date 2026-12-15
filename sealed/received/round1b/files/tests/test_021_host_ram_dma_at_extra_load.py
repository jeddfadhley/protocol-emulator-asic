"""The extra load edge of a RAM read gives the specified DMA arbitration.

SPEC: isa.md 3a and 4 "A transfer happens when the TX FIFO held fewer than 4 words at the start
      of the clock, the host is not writing that engine's FIFO port, and the host is not loading
      a read of `RAM_DATA` in the same clock (the RAM has one read port)." "At most one transfer
      happens per clock: channel 0 goes first if it can transfer, otherwise channel 1."
CONFIDENCE: high
EXPECT: The cycle before r+128, E0 opens a TX slot and E1 pushes BBBB. Initial RAM[20]=CCCC. At
        load/reload E0 is blocked, E1 overwrites the source and E0 later gets BBBB. At commit E0
        has priority and gets CCCC first. Host reads RAM[21]=7777. Its pointer advances once to
        22. Both DMA addresses finish at 21 and both queues drain. GPIO11 goes low after edge
        t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes
        at t.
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
        mov x, osr
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        mov isr, x
        wait 0 gpio 11
        push
        hold: jmp hold
    """)
    await bench.load(1, program.code, origin=0)
    await bench.write(0x51, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0xaaaa)  # E0_X
    await bench.write(0x59, 0xbbbb)  # E1_X
    await bench.write(0x68, 0x0014)  # RAM_ADDR
    await bench.write(0x69, 0xcccc)  # RAM_DATA
    await bench.write(0x69, 0x7777)  # RAM_DATA
    await bench.write(0x68, 0x0015)  # RAM_ADDR
    await bench.write(0x4f, 0x0001)  # E0_FIFO
    await bench.write(0x4f, 0x0002)  # E0_FIFO
    await bench.write(0x4f, 0x0003)  # E0_FIFO
    await bench.write(0x4f, 0x0004)  # E0_FIFO
    await bench.write(0x6a, 0x0094)  # DMA0
    await bench.write(0x6b, 0x8094)  # DMA1
    await bench.start(3)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    r = bench.now + 512
    t = r + 128 - 1
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    loaded = await bench.read_at(r, 0x69)
    assert loaded == 0x7777, f"loaded={loaded:#06x}, expected 0x7777"
    await bench.clocks(25)
    dma0 = await bench.read(0x6a)
    assert dma0 == 0x0015, f"dma0={dma0:#06x}, expected 0x0015"
    dma1 = await bench.read(0x6b)
    assert dma1 == 0x8015, f"dma1={dma1:#06x}, expected 0x8015"
    ram_addr = await bench.read(0x68)
    assert ram_addr == 0x0016, f"ram_addr={ram_addr:#06x}, expected 0x0016"
    await bench.write(0x68, 0x0014)  # RAM_ADDR
    ram_data = await bench.read(0x69)
    assert ram_data == 0xbbbb, f"ram_data={ram_data:#06x}, expected 0xbbbb"
    e0_x = await bench.read(0x49)
    assert e0_x == 0xbbbb, f"e0_x={e0_x:#06x}, expected 0xbbbb"
    e0_status = (await bench.read(0x4d)) & 0x07e0
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    e1_status = (await bench.read(0x5d)) & 0x07e0
    assert e1_status == 0x0000, f"e1_status={e1_status:#06x}, expected 0x0000"
    drive.remove()
