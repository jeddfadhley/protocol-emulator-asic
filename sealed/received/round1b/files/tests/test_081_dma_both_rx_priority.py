"""When both RX channels first become eligible together, channel 1 moves second.

SPEC: isa.md 3a "At most one transfer happens per clock: channel 0 goes first if it can transfer,
      otherwise channel 1."
CONFIDENCE: high
EXPECT: Both engines PUSH at t+1. E0 wins t+2. A read loaded at t+3 still sees E1 pending
        (0x8086). E1 transfers at t+3. Final pointers 6 and 7 and RAM[5:7]=A001,B002 identify
        both words. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the gate
        WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        mov isr, x
        push
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        wait 0 gpio 11
        mov isr, x
        push
        hold: jmp hold
    """)
    await bench.load(1, program.code, origin=0)
    await bench.write(0x51, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0xa001)  # E0_X
    await bench.write(0x59, 0xb002)  # E1_X
    await bench.write(0x6a, 0x8085)  # DMA0
    await bench.write(0x6b, 0x8086)  # DMA1
    await bench.start(3)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    pending_engine1 = await bench.read_at(t + 3, 0x6b)
    assert pending_engine1 == 0x8086, f"pending_engine1={pending_engine1:#06x}, expected 0x8086"
    dma0 = await bench.read(0x6a)
    assert dma0 == 0x8006, f"dma0={dma0:#06x}, expected 0x8006"
    dma1 = await bench.read(0x6b)
    assert dma1 == 0x8007, f"dma1={dma1:#06x}, expected 0x8007"
    await bench.write(0x68, 0x0005)  # RAM_ADDR
    ram_data = await bench.read(0x69)
    assert ram_data == 0xa001, f"ram_data={ram_data:#06x}, expected 0xa001"
    ram_data = await bench.read(0x69)
    assert ram_data == 0xb002, f"ram_data={ram_data:#06x}, expected 0xb002"
    e0_status = (await bench.read(0x4d)) & 0x0700
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    e1_status = (await bench.read(0x5d)) & 0x0700
    assert e1_status == 0x0000, f"e1_status={e1_status:#06x}, expected 0x0000"
    drive.remove()
