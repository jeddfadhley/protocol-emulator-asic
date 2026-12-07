"""An aligned access closer than the documented lead (400 clocks) is refused
with ValueError, before anything reaches the chip.

SPEC: API.md 4a "t must be at least bench.now + 400 when you call; otherwise
      the call raises ValueError".
CONFIDENCE: high
EXPECT: write_at(now + 399) raises ValueError and PIN_OUT stays 0;
        write_at(now + 400) is accepted and PIN_OUT reads 1 << 8.
"""


async def test(bench):
    try:
        await bench.write_at(bench.now + 399, 0x66, 1 << 8)
        refused = False
    except ValueError:
        refused = True
    before = await bench.read(0x63)
    await bench.write_at(bench.now + 400, 0x66, 1 << 8)
    after = await bench.read(0x63)
    assert (refused, before, after) == (True, 0, 0x100), (refused, before, after)
