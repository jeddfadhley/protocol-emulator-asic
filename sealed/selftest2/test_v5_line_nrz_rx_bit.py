"""v5 line decoder: in NRZ mode, RX_BIT (pin 12 of the engine's view) follows the line.

SPEC: v5.md 9: "With `LINECFG.EN` = 1 it replaces that engine's view of input
      pins 12-14", "12 | RX_BIT: the last decoded, destuffed data bit", "NRZ:
      the bit is L", "Write `LINECFG` with the other fields and `EN` = 0
      first, then with `EN` = 1".
CONFIDENCE: high (only the order of events is checked, not exact clocks)
EXPECT: RX_PIN 8, NRZ, BITINC 4096 (16 clocks per bit), SAMPLE 0x80. The line
        idles high, so 1s are delivered and `wait 1 pin 0` (IN_BASE 12)
        completes; `wait 0 pin 0` then waits while the line stays high (pin 9
        stays 0 for 400 clocks). With the line driven low, a 0 is delivered
        within about one bit time and `set pins, 1` raises pin 9.
"""

E0 = 0x40
PROG = """
    wait 1 pin 0
    wait 0 pin 0
    set pins, 1
loop:
    jmp loop
"""


async def test(bench):
    await bench.require("line")
    p = bench.assemble(PROG)
    await bench.load(0, p.code)
    await bench.write(E0 + 0x1, p.prog_reg(0))
    await bench.write(E0 + 0x2, 9 << 4 | 12 << 12)     # SET_BASE 9, IN_BASE 12
    await bench.write(E0 + 0x3, 1 << 4)
    await bench.write(0x78, 0b10)                       # BANK.EXT
    await bench.write(E0 + 0x1, 4096)                   # BITINC
    await bench.write(E0 + 0x2, 0x80)                   # LINEPH.SAMPLE
    await bench.write(E0 + 0x0, 8)                      # LINECFG: RX_PIN 8, NRZ, EN 0
    await bench.write(E0 + 0x0, 8 | 1 << 4)             # ... EN 1
    cfg = await bench.read(E0 + 0x0)
    await bench.write(0x78, 0)
    assert cfg == 0x18, hex(cfg)
    await bench.start(0b001)
    await bench.clocks(400)
    assert (bench.pins >> 9) & 1 == 0, "pin 9 rose while the line was idle high"
    bench.set_inputs(0xFFFF & ~(1 << 8))
    await bench.clocks(100)
    assert (bench.pins >> 9) & 1 == 1, "pin 9 did not rise after the line went low"
