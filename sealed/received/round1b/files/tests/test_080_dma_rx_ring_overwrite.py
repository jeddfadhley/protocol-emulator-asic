"""RX ring mode preserves COUNT through a full lap and overwrites the oldest words.

SPEC: isa.md 3a "A `COUNT` of 255 never decrements: the channel runs forever as a ring buffer,
      and the host follows `ADDR` (used for continuous capture, e.g. the USB sniffer)." "Each
      transfer moves one word, increments `ADDR` (mod 128) and decrements `COUNT`."
CONFIDENCE: high
EXPECT: X=131 gives 132 iterations of JMP X--. Y is emitted then incremented by one. Starting at
        126, 132 writes leave address 2, COUNT=255 and DIR=1. RAM[126,127,0,1,2] holds
        128,129,130,131,4. GPIO11 goes low after edge t-4, is captured at t-3 and satisfies the
        gate WAIT at t-1. The next instruction executes at t.
"""


async def test(bench):
    program = bench.assemble("""
        pull
        wait 0 gpio 11
        set y, 0
        loop: mov isr, y
        push
        mov y, y + osr
        jmp x--, loop
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x49, 0x0083)  # E0_X
    await bench.write(0x4f, 0x0001)  # E0_FIFO
    await bench.write(0x6a, 0xfffe)  # DMA0
    await bench.start(1)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.clocks(1100)
    dma0 = await bench.read(0x6a)
    assert dma0 == 0xff82, f"dma0={dma0:#06x}, expected 0xff82"
    e0_status = (await bench.read(0x4d)) & 0x07e0
    assert e0_status == 0x0000, f"e0_status={e0_status:#06x}, expected 0x0000"
    await bench.write(0x68, 0x007e)  # RAM_ADDR
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0080, f"ram_data={ram_data:#06x}, expected 0x0080"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0081, f"ram_data={ram_data:#06x}, expected 0x0081"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0082, f"ram_data={ram_data:#06x}, expected 0x0082"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0083, f"ram_data={ram_data:#06x}, expected 0x0083"
    ram_data = await bench.read(0x69)
    assert ram_data == 0x0004, f"ram_data={ram_data:#06x}, expected 0x0004"
    drive.remove()
