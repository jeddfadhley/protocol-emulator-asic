"""SPI register sequences shared by the model and chip-level pad regressions."""

from pemu import EngineConfig, assemble, ctrl
from pemu.model import A_CTRL, A_PIN_LATE, A_PIN_OE, A_PIN_OUT, R_PINMAP, engine_base


async def step(b):
    await b.write(A_CTRL, ctrl(step=1))
    await b.run(1)


async def differential_pair_map(b, pads):
    program = assemble("mov pindirs, x\nmov pins, y\nmov pins, x\nout pindirs, 1")
    await b.setup(0, program, 0, EngineConfig(diff=True, x=1, y=0))
    drive_bases, release_bases = set(), set()
    for base in range(16):
        primary = 1 << base
        mirror = 1 << ((base + 1) % 16)
        pair = primary | mirror
        await b.write(engine_base(0) + R_PINMAP, base)
        await b.write(A_PIN_OUT, 0)
        await step(b)  # enable the pair
        assert await b.read(A_PIN_OE) == pair
        for high in (mirror, primary):
            await step(b)
            assert await b.read(A_PIN_OUT) == high
            uio, oe, uo = pads()
            assert (uo << 8 | uio) == high & 0x7fff, base
            assert oe == pair & 0xff, base
        # The dedicated outputs have no OE, and logical pin 15 has no pad.
        if (oe | 0x7f00) & pair == pair:
            drive_bases.add(base)
        await step(b)  # shift a zero from the reset OSR into PINDIRS
        assert await b.read(A_PIN_OE) == 0
        assert pads() == (uio, 0, uo)
        if base in drive_bases and (pads()[1] | 0x7f00) & pair == 0:
            release_bases.add(base)

    assert drive_bases == set(range(14)), drive_bases
    assert release_bases == set(range(7)), release_bases


async def differential_remap(b, pads):
    program = assemble("pull\nout pindirs, 1")
    await b.setup(0, program, 0, EngineConfig(diff=True, out_right=True))
    await b.write(A_PIN_OUT, 0b1001)
    await b.start(1)

    async def check_oe(expected):
        assert await b.read(A_PIN_OE) == expected
        assert pads() == (0b1001, expected, 0)

    async def write_dirs(bit, expected):
        await b.push(0, bit)
        await b.run(4)  # PULL, OUT, then wait for the next word
        await check_oe(expected)

    await write_dirs(1, 0b0011)
    await b.write(engine_base(0) + R_PINMAP, 2)
    await check_oe(0b0011)
    await write_dirs(1, 0b1111)
    await write_dirs(0, 0b0011)
    await b.write(engine_base(0) + R_PINMAP, 0)
    await write_dirs(0, 0)


async def differential_late_pair(b, pads):
    """A late MOV to a differential pair makes both pins late, at every
    OUT_BASE, including the pair that wraps from pin 15 to pin 0."""
    program = assemble("mov pins, x late")
    await b.setup(0, program, 0, EngineConfig(diff=True, x=1))
    for base in range(16):
        primary = 1 << base
        mirror = 1 << ((base + 1) % 16)
        await b.write(engine_base(0) + R_PINMAP, base)
        await b.write(A_PIN_OUT, 0)  # also clears every late flag
        assert await b.read(A_PIN_LATE) == 0, base
        await step(b)
        assert await b.read(A_PIN_OUT) == primary, base
        assert await b.read(A_PIN_LATE) == primary | mirror, base
