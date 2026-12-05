"""v5 CRC-32: feeding "123456789" LSB first gives the standard check value.

SPEC: v5.md 6.1: "For a byte sequence D, after feeding D the value
      `bitrev32(~{V, H})` equals the standard CRC-32 of D (as computed by
      `zlib.crc32`)"; Ethernet example: "`CRCPOLY` = 0x04C1, `CRCPOLY_X` =
      0x1DB7; preset `V` = `H` = 0xFFFF".
CONFIDENCE: high
EXPECT: zlib.crc32(b"123456789") = 0xCBF43926. One byte per FIFO word, sent
        with `out null, 1` x 8, OUT_RIGHT (LSB first), CRC_OUT, CRC32.
"""
import zlib

E0 = 0x40
PROG = """
.wrap_target
    pull block
    set x, 7
bit:
    out null, 1
    jmp x--, bit
.wrap
"""


def bitrev32(v):
    return int(f"{v:032b}"[::-1], 2)


async def test(bench):
    await bench.require("crc32")
    p = bench.assemble(PROG)
    await bench.load(0, p.code)
    await bench.write(E0 + 0x1, p.prog_reg(0))
    await bench.write(E0 + 0x4, 1 << 1 | 1 << 13 | 1 << 14)   # OUT_RIGHT, CRC_OUT, CRC32
    await bench.write(E0 + 0x7, 0x04C1)
    await bench.write(E0 + 0x8, 0xFFFF)
    await bench.write(0x78, 0b10)                              # BANK.EXT
    await bench.write(E0 + 0x7, 0x1DB7)                        # CRCPOLY_X
    await bench.write(E0 + 0x8, 0xFFFF)                        # CRC_X
    await bench.write(0x78, 0)
    await bench.start(0b001)
    for b in b"123456789":
        await bench.write(E0 + 0xF, b)
        await bench.clocks(40)
    await bench.clocks(100)
    v = await bench.read(E0 + 0x8)
    await bench.write(0x78, 0b10)
    h = await bench.read(E0 + 0x8)
    await bench.write(0x78, 0)
    got = bitrev32(~(v << 16 | h) & 0xFFFFFFFF)
    assert got == zlib.crc32(b"123456789") == 0xCBF43926, f"V={v:#06x} H={h:#06x} -> {got:#010x}"
