"""can_rx_line.pasm with a DLC of 9-15 (review 14 Dec 2026, D2): a classic
CAN frame then still carries 8 data bytes, so the receiver must count
8 x min(DLC, 8) data bits, as can_rx.pasm does. Before the cap it counted
8 x DLC, read past the CRC and never acknowledged the frame."""

import asyncio
import types

from pemu import can
from pemu.bench import ModelBench
import pemu.scenarios  # noqa: F401  (loads scenarios_v5 in the right order)
from pemu.periph_ext import CanNode
from pemu.scenarios_v5 import _can_line_start, can_line_split, dma_addr


def _with_dlc(dlc_of):
    """The can module, but frame_fields writes dlc_of[(ident, data)] as the
    DLC when given (the data stays 8 bytes)."""
    def frame_fields(ident, data=b"", rtr=False, bad_crc=False):
        dlc = dlc_of.get((ident, bytes(data)), len(data))
        bits = [0] + can._bits(ident, 11) + [int(rtr), 0, 0] + can._bits(dlc, 4)
        for byte in ([] if rtr else data):
            bits += can._bits(byte, 8)
        return bits + can._bits(can.crc15(bits) ^ int(bad_crc), 15)

    def frame_bits(ident, data=b"", rtr=False, bad_crc=False):
        body = can.stuff(frame_fields(ident, data, rtr, bad_crc))
        levels = body + [1, 1, 1] + [1] * 7
        ack_slot = len(body) + 1
        return levels, [int(lv == 1 and i != ack_slot) for i, lv in enumerate(levels)]

    mod = types.SimpleNamespace(**{k: getattr(can, k) for k in dir(can) if not k.startswith("__")})
    mod.frame_fields, mod.frame_bits = frame_fields, frame_bits
    return mod


async def _run(b, frames, dlc_of):
    tx = CanNode(50, tx_queue=frames, ack=False, name="tx")
    tx.can = _with_dlc(dlc_of)
    await _can_line_start(b, tx)
    await b.run_until(lambda: not tx.queue and tx.phase is None, limit=len(frames) * 200 * 50)
    await b.run(4 * 50)
    words = await b.ram_read(0, await dma_addr(b, 0))
    return tx, words


def test_dlc_9_to_15_mean_8_bytes():
    frames = [(0x555, bytes(range(8))), (0x123, b"PEMU"), (0x7A0, b"\xff" * 8)]
    dlc_of = {(0x555, bytes(range(8))): 12, (0x7A0, b"\xff" * 8): 15}
    tx, words = asyncio.run(_run(ModelBench(), frames, dlc_of))
    assert not tx.errors, tx.errors
    assert tx.acked == [True, True, True], tx.acked
    got = can_line_split(words)
    assert [(i, d) for i, d, _ in got] == frames, got
    assert [st for *_, st in got] == [0xFFFF] * 3, got
    assert words[1] == 12                 # the DLC word is as sent
