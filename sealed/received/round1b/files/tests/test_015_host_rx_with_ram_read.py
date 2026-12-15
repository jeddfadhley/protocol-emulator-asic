"""RAM_DATA and RX DMA preserve their separate word and address effects.

SPEC: isa.md 3a "A transfer happens when the RX FIFO held at least one word at the start of the
      clock, the host is not committing a read of that FIFO port, and the host is not writing
      `RAM_DATA` in the same clock."
CONFIDENCE: high
EXPECT: PUSH at t+1 supplies BEEF. At t+2 DMA can store at 6 unless the host writes RAM_DATA,
        when DMA retries at t+3. Host address starts at 5 (7777). A host read loads 7777 and
        increments at commit. RX drains and DMA retains DIR with count zero. GPIO11 goes low
        after edge t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next
        instruction executes at t.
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
    await bench.write(0x49, 0xbeef)  # E0_X
    await bench.write(0x68, 0x0005)  # RAM_ADDR
    await bench.write(0x69, 0x7777)  # RAM_DATA
    await bench.write(0x69, 0x8888)  # RAM_DATA
    await bench.write(0x68, 0x0005)  # RAM_ADDR
    await bench.write(0x6a, 0x8086)  # DMA0
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    loaded = await bench.read_at(t + 2, 0x69)
    assert loaded == 0x7777, f"loaded={loaded:#06x}, expected 0x7777"
    await bench.clocks(5)
    dma0 = await bench.read(0x6a)
    assert dma0 == 0x8007, f"dma0={dma0:#06x}, expected 0x8007"
    ram_addr = await bench.read(0x68)
    assert ram_addr == 0x0006, f"ram_addr={ram_addr:#06x}, expected 0x0006"
    e0_status = (await bench.read(0x4d)) & 0x07e0
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    await bench.write(0x68, 0x0005)  # RAM_ADDR
    ram_data = await bench.read(0x69)
    assert ram_data == 0x7777, f"ram_data={ram_data:#06x}, expected 0x7777"
    ram_data = await bench.read(0x69)
    assert ram_data == 0xbeef, f"ram_data={ram_data:#06x}, expected 0xbeef"
    drive.remove()
