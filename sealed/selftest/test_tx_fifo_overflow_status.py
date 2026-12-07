"""A push to a full TX FIFO is dropped and sets TX_OVERFLOW; write-1 clears it.

SPEC: isa.md register map, engine offset 0xF: "write: push to the TX FIFO
      (dropped and TX_OVERFLOW set when full)"; STATUS "[7:5] TX level ...
      [14] TX_OVERFLOW. Write 1 to bits 12-14 to clear them."; FIFOs are 4x16
      (isa.md 2); CTRL [8] FLUSH0 "empties both FIFOs".
CONFIDENCE: high
EXPECT: engine 0 disabled; push 5 words -> TX level 4, TX_OVERFLOW 1; write
        STATUS = 1 << 14 -> TX_OVERFLOW 0, level still 4; FLUSH0 -> level 0.
"""

E0 = 0x40


async def test(bench):
    st = await bench.read(E0 + 0xD)
    assert (st >> 5) & 7 == 0 and not st >> 14 & 1, f"after reset STATUS = {st:#06x}"
    for w in (0x1111, 0x2222, 0x3333, 0x4444, 0x5555):
        await bench.write(E0 + 0xF, w)
    st = await bench.read(E0 + 0xD)
    assert (st >> 5) & 7 == 4, f"TX level {(st >> 5) & 7}, STATUS = {st:#06x}"
    assert st >> 14 & 1, f"TX_OVERFLOW not set, STATUS = {st:#06x}"
    await bench.write(E0 + 0xD, 1 << 14)
    st = await bench.read(E0 + 0xD)
    assert not st >> 14 & 1, f"TX_OVERFLOW not cleared, STATUS = {st:#06x}"
    assert (st >> 5) & 7 == 4
    await bench.write(0x60, 1 << 8)            # CTRL: FLUSH0 (engines stay disabled)
    st = await bench.read(E0 + 0xD)
    assert (st >> 5) & 7 == 0, f"TX level after flush {(st >> 5) & 7}"
