"""IEEE-488 (GPIB), parallel bus: PEMU engine 0 is the controller and talker.

The firmware (gpib_talker.pasm) drives DIO1-8, EOI, ATN and DAV and runs the
three-wire handshake against NRFD/NDAC. The listener on the other side of
the bus is modelled here (a device on ui_in[0] = NRFD and ui_in[1] = NDAC):
it answers the handshake and records what it accepted.

Each message from rng is a complete GPIB transaction:
  ATN: UNL, MTA (the controller's talk address), LAD (a listener),
       optionally a secondary address, optionally an addressed command
  data: 1-16 random bytes, EOI with the last
  ATN: UNT (and sometimes UNL)
The decoder's "raw" class shows every byte handshaked on the bus: "/xx"
for ATN (command) bytes, "xx" for data bytes, lower-case hex.
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_OE, A_PIN_SET  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DIV = 24                                    # tick = 25 clocks = 0.5 us

# Pins (see gpib_talker.pasm).
DIO = [8, 9, 10, 11, 12, 13, 14, 0]         # DIO1..DIO8
EOI, ATN, DAV = 1, 2, 3
NRFD_UI, NDAC_UI = 0, 1                     # ui_in bits (inputs 8, 9)

DECODER = "ieee488"
CHANNELS = {f"dio{i + 1}": p for i, p in enumerate(DIO)}
CHANNELS.update({"eoi": EOI, "atn": ATN, "dav": DAV,
                 "nrfd": 16 + NRFD_UI, "ndac": 16 + NDAC_UI})
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "raw"

UNL, UNT = 0x3F, 0x5F
COMMANDS = [0x01, 0x04, 0x08]               # GTL, SDC, GET (addressed commands)


class Listener:
    """An acceptor (AH function) on the bus. Lines are active low: NRFD
    high = ready for data, NDAC high = data accepted."""

    def __init__(self, rng):
        self.rng = rng
        self.nrfd, self.ndac = 1, 0         # idle: ready, nothing accepted
        self.state, self.count = "ready", 0
        self.got = []                       # (byte, atn, eoi)

    def _delay(self):
        return self.rng.randrange(5, 60)    # 100 ns .. 1.2 us

    def step(self, w):
        dav = not (w >> DAV) & 1
        if self.count:
            self.count -= 1
            return
        if self.state == "ready" and dav:
            byte = sum((((w >> p) & 1) ^ 1) << i for i, p in enumerate(DIO))
            self.got.append((byte, not (w >> ATN) & 1, not (w >> EOI) & 1))
            self.nrfd = 0                   # busy with this byte
            self.state, self.count = "accept", self._delay()
        elif self.state == "accept":
            self.ndac = 1                   # data accepted
            self.state = "wait_dav_off"
        elif self.state == "wait_dav_off" and not dav:
            self.ndac = 0
            self.state, self.count = "rearm", self._delay()
        elif self.state == "rearm":
            self.nrfd = 1                   # ready for the next byte
            self.state = "ready"


class Line:
    """One ui_in bit of the listener; the NRFD one steps the listener."""

    def __init__(self, lst, name, steps):
        self.lst, self.name, self.steps = lst, name, steps

    def step(self, wires):
        if self.steps:
            self.lst.step(wires)
        return getattr(self.lst, self.name)


def make_messages(rng):
    words = []                              # (byte, atn, eoi)
    me = rng.randrange(31)                  # the controller's own address
    for _ in range(rng.randrange(4, 8)):
        dev = rng.choice([a for a in range(31) if a != me])
        words += [(UNL, 1, 0), (0x40 | me, 1, 0), (0x20 | dev, 1, 0)]
        if rng.random() < 0.4:
            words.append((0x60 | rng.randrange(32), 1, 0))
        if rng.random() < 0.3:
            words.append((rng.choice(COMMANDS), 1, 0))
        data = [rng.randrange(256) for _ in range(rng.randrange(1, 17))]
        words += [(b, 0, int(i == len(data) - 1)) for i, b in enumerate(data)]
        words.append((UNT, 1, 0))
        if rng.random() < 0.5:
            words.append((UNL, 1, 0))
    return words


async def scenario(b, rng):
    words = make_messages(rng)
    lst = Listener(random.Random(rng.random()))
    b.ui(Line(lst, "nrfd", True), NRFD_UI)
    b.ui(Line(lst, "ndac", False), NDAC_UI)

    prog = assemble_file(os.path.join(HERE, "gpib_talker.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=8, out_count=11, set_base=EOI, set_count=1,
                       side_base=DAV, out_right=True, in_right=True)
    await b.setup(0, prog, 0, cfg)
    # Idle levels: EOI, ATN, DAV and DIO8 (uio 0-3) high (false), then driven.
    await b.write(A_PIN_SET, 0x000F)
    await b.write(A_PIN_OE, 0x000F)
    await b.start(1)
    await b.send(0, [v | e << 8 | a << 9 for v, a, e in words])
    await b.run_until(lambda: len(lst.got) == len(words) and lst.state == "ready"
                      and lst.count == 0)
    await b.run(400)
    assert lst.got == [(v, bool(a), bool(e)) for v, a, e in words], "listener saw other bytes"
    return [("/" if a else "") + f"{v:02x}" for v, a, e in words]
