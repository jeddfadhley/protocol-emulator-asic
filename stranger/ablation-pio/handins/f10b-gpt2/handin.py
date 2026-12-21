"""ORDINAL-4 sender. The host only packs bytes and relays the check result."""
import os

from pemu import EngineConfig, assemble_file, ctrl
from pemu.host import ctrl2
from pemu.model import A_CTRL, A_CTRL2, A_PIN_OE, A_PIN_OUT


_HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    programs = (
        ("check", EngineConfig(in_base=12, out_base=12, out_count=4,
                               set_base=12, set_count=4, autopull=True,
                               out_right=True)),
        ("ordinal", EngineConfig(clkdiv=3, side_base=4, set_base=7,
                                 set_count=5, out_base=7, autopull=True)),
        ("wires", EngineConfig(clkdiv=3, in_base=4, jmp_pin=7,
                               out_count=4, set_count=4, out_right=True)),
    )
    for engine, (name, cfg) in enumerate(programs):
        program = assemble_file(os.path.join(_HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, cfg)

    await bench.write(A_PIN_OUT, 0xFFFF)
    await bench.write(A_PIN_OE, 0xFF)
    # Engine 2 starts in a flag wait. Restart all three on a common clock.
    await bench.write(A_CTRL2, ctrl2(enable=4))
    await bench.write(A_CTRL, ctrl(enable=3, restart=7, loopback=True))
    # The initial table entry runs once before ordinal parks the bus high.
    # The check engine needs that state before using loopback as scratch.
    await bench.run(48)


def _pairs(values, order):
    return [int.from_bytes(bytes(values[i:i + 2]).ljust(2, b"\0"), order)
            for i in range(0, len(values), 2)]


async def send(bench, msg):
    payload = [msg["tag"], *msg["data"]]
    await bench.send(0, [len(msg["data"]), *_pairs(payload[::-1], "little")])
    check, = await bench.drain(0, 1)
    await bench.send(1, _pairs([len(payload), *payload, check], "big"))
