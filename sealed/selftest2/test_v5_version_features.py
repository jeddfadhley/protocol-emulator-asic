"""v5 identification: VERSION reads 5 and FEATURES has only defined fields.

SPEC: v5.md 1: "VERSION | read only | `0x0005`"; FEATURES "[5:3] ENGINES the
      number of engines (2 or 3)", "[7:6] RAM ... 0 = 1,024 words", "[15:8] - 0".
CONFIDENCE: high
EXPECT: VERSION = 5; FEATURES[15:8] = 0; ENGINES in {2, 3}; RAM = 0; a write
        to FEATURES changes nothing (read only).
"""


async def test(bench):
    assert await bench.read(0x6E) == 5
    f = await bench.read(0x7D)
    assert f >> 8 == 0 and (f >> 3) & 7 in (2, 3) and (f >> 6) & 3 == 0, hex(f)
    await bench.write(0x7D, 0xFFFF)
    assert await bench.read(0x7D) == f
    d = await bench.features()
    assert d["raw"] == f and d["engines"] == (f >> 3) & 7 and d["ram_words"] == 1024, d
