"""TX COUNT 5 ends on its exact eligible edge and delivers the ordered RAM words.

SPEC: isa.md 3a "Each transfer moves one word, increments `ADDR` (mod 128) and decrements
      `COUNT`." "A transfer happens when the TX FIFO held fewer than 4 words at the start of the
      clock, the host is not writing that engine's FIFO port, and the host is not loading a read
      of `RAM_DATA` in the same clock (the RAM has one read port)."
CONFIDENCE: high
EXPECT: TX is full before PULL at t. Its next four pulls allow consecutive transfers from t+1.
        Even for COUNT 5 the fifth transfer still sees a free slot. At load t+5, one word remains
        at address 2. Afterwards COUNT is zero, ADDR=3. Discard four priming words, then for each
        RAM word reverse16((X+word) mod 65536), starting at zero. X=0x5548. Both FIFOs end empty.
        RAM is unchanged. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the
        gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        pull
        pull
        pull
        pull
        pull
        mov x, x + osr
        mov x, ::x
        pull
        mov x, x + osr
        mov x, ::x
        pull
        mov x, x + osr
        mov x, ::x
        pull
        mov x, x + osr
        mov x, ::x
        pull
        mov x, x + osr
        mov x, ::x

        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x68, 0x007e)  # RAM_ADDR
    await bench.write(0x69, 0x4102)  # RAM_DATA
    await bench.write(0x69, 0xbeef)  # RAM_DATA
    await bench.write(0x69, 0x0801)  # RAM_DATA
    await bench.write(0x69, 0x3059)  # RAM_DATA
    await bench.write(0x69, 0xd01e)  # RAM_DATA
    await bench.write(0x4f, 0x0001)  # E0_FIFO
    await bench.write(0x4f, 0x0002)  # E0_FIFO
    await bench.write(0x4f, 0x0003)  # E0_FIFO
    await bench.write(0x4f, 0x0004)  # E0_FIFO
    await bench.write(0x6a, 0x02fe)  # DMA0
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    before_last = await bench.read_at(t + 5, 0x6a)
    assert before_last == 0x0082, f"before_last={before_last:#06x}, expected 0x0082"
    await bench.clocks(30)
    dma0 = await bench.read(0x6a)
    assert dma0 == 0x0003, f"dma0={dma0:#06x}, expected 0x0003"
    e0_x = await bench.read(0x49)
    assert e0_x == 0x5548, f"e0_x={e0_x:#06x}, expected 0x5548"
    e0_status = (await bench.read(0x4d)) & 0x07e0
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    await bench.write(0x68, 0x007e)  # RAM_ADDR
    ram_data = await bench.read(0x69)
    assert ram_data == 0x4102, f"ram_data={ram_data:#06x}, expected 0x4102"
    ram_data = await bench.read(0x69)
    assert ram_data == 0xbeef, f"ram_data={ram_data:#06x}, expected 0xbeef"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0801, f"ram_data={ram_data:#06x}, expected 0x0801"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x3059, f"ram_data={ram_data:#06x}, expected 0x3059"
    ram_data = await bench.read(0x69)
    assert ram_data == 0xd01e, f"ram_data={ram_data:#06x}, expected 0xd01e"
    drive.remove()
