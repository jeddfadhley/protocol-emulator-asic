"""RC-5 (extended) infrared transmitter on PEMU, judged by sigrok's ir_rc5.

rc5_tx.pasm makes every edge; the host only packs each frame's 14 bits
(S1, S2, toggle, 5 address bits, 6 command bits) into one FIFO word.
The decoder runs with protocol=extended, so S2 is the inverted command bit 6
and commands are 0..127; the checked class "command" carries, per frame,
'CMD[6]#: <S2>' and 'Command: <c> (<name>)'.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN = 12                       # uo_out[4]
DIV = 1388                     # 1389 clocks per tick, 32 ticks per half-bit
DECODER = "ir_rc5"
CHANNELS = {"ir": PIN}
OPTIONS = {"polarity": "active-low", "protocol": "extended"}
SAMPLERATE = 50e6
ANNOTATION = "command"
POLL = 16 * (DIV + 1)          # host polls STATUS every half half-bit
N_FRAMES = 8

# The RC-5 command names that sigrok's ir_rc5 shows (its lists.py).
_DIGITS = {i: str(i) for i in range(10)}
_TV = {**_DIGITS, **{10: '-/--', 11: 'Channel/program', 12: 'Standby', 13: 'Mute',
                       14: 'Personal preferences', 15: 'Display', 16: 'Volume up',
                       17: 'Volume down', 18: 'Brightness up', 19: 'Brightness down',
                       20: 'Saturation up', 21: 'Saturation down', 32: 'Program up',
                       33: 'Program down'}}
_VCR = {**_DIGITS, **{10: '-/--', 12: 'Standby', 32: 'Program up', 33: 'Program down',
                       50: 'Fast rewind', 52: 'Fast forward', 53: 'Play', 54: 'Stop',
                       55: 'Recording'}}
_VCR_ADDRS = (5, 6)            # systems VCR1, VCR2


def frame_word(toggle, addr, cmd):
    s2 = 0 if cmd & 0x40 else 1                       # extended RC-5
    bits = (1 << 13) | (s2 << 12) | (toggle << 11) | (addr << 6) | (cmd & 0x3F)
    return bits << 2


def texts(addr, cmd):
    s2 = 0 if cmd & 0x40 else 1
    table = _VCR if addr in _VCR_ADDRS else _TV
    return [f"CMD[6]#: {s2}", f"Command: {cmd} ({table.get(cmd, 'Unknown')})"]


async def scenario(b, rng):
    n = N_FRAMES
    toggle = rng.randrange(2)
    frames = []
    for _ in range(n):
        toggle ^= 1                                   # a new key press each frame
        frames.append((toggle, rng.randrange(32), rng.randrange(128)))
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "rc5_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, set_base=PIN, set_count=1, out_count=1)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)                # the receiver output idles high
    await b.start(1)
    for f in frames:
        while (await b.status(0)) >> 5 & 7 >= 4:      # TX FIFO full: let a frame go
            await b.run(POLL)
        await b.push(0, frame_word(*f))
    while True:                                       # until the last frame is out:
        st = await b.status(0)                        # FIFO empty, stalled on pull
        if st >> 5 & 7 == 0 and st >> 11 & 1:
            break
        await b.run(POLL)
    await b.run(64 * (DIV + 1))                       # a little idle at the end
    want = []
    for t, a, c in frames:
        want += texts(a, c)
    return want
