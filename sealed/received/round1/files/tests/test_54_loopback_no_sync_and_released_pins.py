"""Loopback reads released bidirectional pins high and internal outputs immediately, even for late writes.

SPEC: isa.md 1 Loopback mode; Half-clock timing "pins 0-7 read
      `PIN_OE ? PIN_OUT : 1` (a released pin reads as pulled up), and pins 8-15 read `PIN_OUT`. There is no
      synchronizer delay in loopback."; "`PIN_OUT`, the loopback and everything
      else inside the chip see the new value at once."
CONFIDENCE: high
EXPECT: All external inputs low, OE=0 and OUT=0. Late MOV high on dedicated pin8 then MOV X,PINS next tick: 0x01FF (low byte released high). Later SET PINDIRS on pin0 and MOV Y,PINS: 0x01FE, with driven pin0 low.
"""

PROGRAM = """
set y, 1
mov pins, y late
mov x, pins
set pindirs, 1
mov y, pins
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
    bench.set_inputs(0)
    await load(bench,PROGRAM,pinmap=8,pincfg=1|(1<<4))
    await bench.start(1,loopback=True)
    await bench.clocks(30)
    xy=[await bench.read(a) for a in (0x49,0x4A)]
    assert xy==[0x01FF,0x01FE],xy
