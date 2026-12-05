"""v5 MAC: MULA/MUL give the signed product, and an mget right after MUL stalls 2 ticks.

SPEC: v5.md 7.3: "9 | MULA | `A` <- value ... | 0", "10 | MUL | `ACC` <- `A` x
      value | 2"; 7.2 "With `CLKDIV` = 0, an `mget` right after an `mput`
      stalls exactly B ticks"; 7.4 "1 | ACC0 | `ACC[15:0]`"; 7.1 MAC_ACC0/1.
CONFIDENCE: high
EXPECT: X = -3, Y = 7, owner 0, EN. Hand-encoded (v5.md 7.2):
        0 mput mula, x = 0x8019; 1 mput mul, y = 0x803A; 2 mget x, acc0 = 0x8091;
        3 mov y, time = 0xA045; 4 jmp 4 = 0x0004. EN0 at edge w (CLKDIV 0):
        ticks at w+1 (word 0), w+2 (word 1), w+3 and w+4 stall (word 2),
        w+5 completes word 2, w+6 word 3 reads TIME = 5 (the ticks at
        w+1 .. w+5). X = ACC0 = -21 = 0xFFEB, MAC_ACC1 = 0xFFFF, MAC_CTRL = 4.
"""

E0 = 0x40
WORDS = [0x8019, 0x803A, 0x8091, 0xA045, 0x0004]


async def test(bench):
    await bench.require("mac")
    await bench.load(0, WORDS)
    await bench.write(E0 + 0x1, 63 << 10)
    await bench.write(E0 + 0x9, 0xFFFD)
    await bench.write(E0 + 0xA, 7)
    await bench.write(0x7A, 0b100)                    # MAC_CTRL: OWNER 0, EN
    w = bench.now + 500
    await bench.write_at(w, 0x60, 0b01)
    await bench.clocks(600)
    x, y = await bench.read(E0 + 0x9), await bench.read(E0 + 0xA)
    acc = [await bench.read(a) for a in (0x7A, 0x7B, 0x7C)]
    assert x == 0xFFEB and acc == [0x0004, 0xFFEB, 0xFFFF], (hex(x), [hex(a) for a in acc])
    assert y == 5, f"TIME read by word 3 = {y}, expected 5 (2 stall ticks)"
