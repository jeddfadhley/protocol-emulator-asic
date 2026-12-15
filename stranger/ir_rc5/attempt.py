"""RC-5 transmitter on PEMU, judged by sigrok's ir_rc5 decoder.

The firmware (rc5_tx.pasm) Manchester-encodes 14-bit RC-5 frames on pin 8
(uo_out[0]) with 889.9 us half bits (44,500 clocks at 50 MHz, the decoder's
own halfbit). The host only pushes one word per frame (the frame's bits,
MSB first); every edge and its timing comes from the engine.

The output is the IR LED drive without carrier (active high: mark = 1), so
the decoder runs with polarity=active-high. Messages: random address (5
bits), command (6 bits) and toggle bit from rng; start bits 1, 1 (standard
RC-5). The checked annotation class is "command", whose text is derived
from the command and (via VCR/TV table choice) the address.
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import R_STATUS, engine_base  # noqa: E402

PIN = 8                        # uo_out[0], always driven, resets low (idle)
DIV = 1779                     # 1780 clocks per tick; half bit = 25 ticks
DECODER = "ir_rc5"
CHANNELS = {"ir": PIN}
OPTIONS = {"polarity": "active-high", "protocol": "standard"}
SAMPLERATE = 50e6
ANNOTATION = "command"
NFRAMES = 6

_spec = importlib.util.spec_from_file_location(
    "rc5_lists", os.path.join(HERE, "..", "..", "decoder", "ir_rc5", "lists.py"))
_lists = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_lists)


def expected_text(addr, cmd):
    """What the decoder's 'command' annotation says (its longest text)."""
    x = _lists.system.get(addr, ['Unknown', 'Unk'])
    kind = 'VCR' if x[1] in ('VCR1', 'VCR2') else 'TV'
    name = _lists.command[kind].get(cmd, ['Unknown', 'Unk'])[0]
    return 'Command: %d (%s)' % (cmd, name)


async def scenario(b, rng):
    frames = []
    for _ in range(NFRAMES):
        toggle, addr, cmd = rng.randrange(2), rng.randrange(32), rng.randrange(64)
        bits = (1 << 13) | (1 << 12) | (toggle << 11) | (addr << 6) | cmd
        frames.append((bits << 2, addr, cmd))
    prog = assemble_file(os.path.join(HERE, "rc5_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN,
                       set_count=1)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    await b.send(0, [w for w, _, _ in frames], polls=10_000_000)
    # Wait until the engine has sent everything and is back at its pull
    # (TX FIFO empty and stalled), polling now and then.
    st = engine_base(0) + R_STATUS
    for _ in range(1000):
        await b.run(50_000)
        s = await b.read(st, pop=False)
        if ((s >> 5) & 7) == 0 and (s >> 11) & 1:
            break
    else:
        raise TimeoutError("transmitter never finished")
    return [expected_text(a, c) for _, a, c in frames]
