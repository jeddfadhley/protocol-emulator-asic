"""When both RX channels become eligible together, channel 0 transfers before channel 1.

SPEC: isa.md 3a "At most one transfer
      happens per clock: channel 0 goes first if it can transfer, otherwise channel
      1."; "RX FIFO
      held at least one word at the start of the clock"
CONFIDENCE: medium (the test uses a shared restart with divider zero to align both pushes)
EXPECT: RX DMA0 and RX DMA1 each target RAM address 37 with COUNT=1.
        Both engines push on their second tick. Both RX FIFOs first become
        eligible on the following clock. Channel0 writes 0x1357 first;
        channel1 writes 0x2468 next, overwriting address37. Both channels
        finish with ADDR=38, COUNT=0, DIR=1 (0x8026).
"""

PROGRAM = """
in x, 16
push block
halt: jmp halt
"""

async def load(bench, source, *, engine=0, origin=0, clkdiv=0, pinmap=0, pincfg=0, shift=0, timeout=None):
    p = bench.assemble(source)
    base = 0x40 + 16 * engine
    await bench.load(engine, p.code, origin=origin)
    await bench.write(base + 0, clkdiv)
    await bench.write(base + 1, (origin // 4) | (p.wrap_bottom << 4) | (p.wrap_top << 10))
    await bench.write(base + 2, pinmap)
    await bench.write(base + 3, pincfg | (p.side_count << 7) | (int(p.side_pindir) << 9))
    await bench.write(base + 4, shift)
    if timeout is not None:
        await bench.write(base + 5, timeout)
        await bench.write(base + 6, p.trap)

async def test(bench):
    await load(bench,PROGRAM,engine=0)
    await load(bench,PROGRAM,engine=1)
    await bench.write(0x49,0x1357)
    await bench.write(0x59,0x2468)
    await bench.write(0x6A,0x8000|(1<<7)|37)
    await bench.write(0x6B,0x8000|(1<<7)|37)
    await bench.start(3)
    await bench.clocks(30)
    dma=[await bench.read(a) for a in (0x6A,0x6B)]
    await bench.write(0x68,37)
    word=await bench.read(0x69)
    assert (dma,word)==([0x8026,0x8026],0x2468),(dma,hex(word))
