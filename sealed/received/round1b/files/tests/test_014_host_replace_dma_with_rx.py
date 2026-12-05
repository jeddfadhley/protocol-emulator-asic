"""DMA0 and RX DMA preserve their separate word and address effects.

SPEC: isa.md 3a "A host write to a `DMAn` register in the same clock as a transfer replaces the
      channel's own `ADDR`/`COUNT` update, but the transfer itself still happens (the word
      moves); FLUSH empties the FIFOs after any transfer in that clock."
CONFIDENCE: high
EXPECT: PUSH at t+1 supplies BEEF. At t+2 DMA can store at 6 unless the host writes RAM_DATA,
        when DMA retries at t+3. Host address starts at 5 (7777). Host DMA0 receives 0x802a. RX
        drains and DMA retains DIR with count zero. GPIO11 goes low after edge t-4, is captured
        at t-3 and satisfies the gate WAIT at t-1. The next instruction executes at t.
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
    await bench.write_at(t + 2, 0x6a, 0x802a)  # DMA0
    await bench.clocks(5)
    dma0 = await bench.read(0x6a)
    assert dma0 == 0x802a, f"dma0={dma0:#06x}, expected 0x802a"
    ram_addr = await bench.read(0x68)
    assert ram_addr == 0x0005, f"ram_addr={ram_addr:#06x}, expected 0x0005"
    e0_status = (await bench.read(0x4d)) & 0x07e0
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    await bench.write(0x68, 0x0005)  # RAM_ADDR
    ram_data = await bench.read(0x69)
    assert ram_data == 0x7777, f"ram_data={ram_data:#06x}, expected 0x7777"
    ram_data = await bench.read(0x69)
    assert ram_data == 0xbeef, f"ram_data={ram_data:#06x}, expected 0xbeef"
    drive.remove()
