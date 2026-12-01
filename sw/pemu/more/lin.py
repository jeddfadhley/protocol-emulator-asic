"""LIN (Local Interconnect Network): the slow, cheap bus inside car doors,
seats and mirrors. The chip is a responder (slave) node.

LIN is one wire with a pull-up. Any node can pull it low ("dominant"); when
nobody does it is high ("recessive"). The commander (master) runs a schedule:
for each frame it sends a header, a long low "break" (at least 13 bit
times), a short high "delimiter", the sync byte 0x55 and a protected
identifier (PID): a 6-bit frame ID plus two parity bits. Exactly one node,
the publisher of that ID, then sends 1-8 data bytes and a checksum. Bytes
are ordinary UART bytes (start bit, 8 data bits LSB first, stop bit) at
19,200 baud. LIN 2.x uses the "enhanced" checksum: add the PID and the data
bytes, wrapping each carry back into the sum, then invert.

The chip (sw/programs/lin.pasm) watches the bus, finds every break, reads
the header and, when it is the one header it answers, sends the bytes the
host has loaded into the packet RAM. A header with the right ID but wrong
parity bits does not match, so it is ignored. Headers for other IDs are not
answered and not received (only logged). The host prepares the response
bytes, including the checksum, as a LIN driver does in a microcontroller;
the chip does all the timing.

The commander model below is written from the LIN 2.x specification: it
sends headers (and the responses of the frames it publishes itself), and
receives responses with its own UART, checking every bit edge, the stop
bits, the checksum, the frame-time limit (1.4 x nominal) and that nobody
drives the bus while it sends.
"""

import math

from ..host import EngineConfig
from ..periph import bit as wire_bit
from . import program

LIN_PIN = 0                 # uio[0], open drain with a pull-up
REAL_CLKDIV = 162           # 16 ticks a bit: 2608 clocks = 19,172 baud at 50 MHz
LIN_DIV = 3                 # the scenarios: 64 clocks a bit (41x faster than real)
LIN_BIT = 16 * (LIN_DIV + 1)
BREAK_TICKS = 11 * 16 - 2   # TIMEOUT: a low of 11 bits is a break


# ----- protocol helpers -----

def pid(frame_id):
    """Protected identifier: ID[5:0], P0 = ID0^ID1^ID2^ID4, P1 = ~(ID1^ID3^ID4^ID5)."""
    b = [(frame_id >> i) & 1 for i in range(6)]
    p0 = b[0] ^ b[1] ^ b[2] ^ b[4]
    p1 = 1 ^ b[1] ^ b[3] ^ b[4] ^ b[5]
    return frame_id & 0x3F | p0 << 6 | p1 << 7


def pid_ok(p):
    return pid(p & 0x3F) == p


def checksum(p, data):
    """LIN 2.x enhanced checksum (classic for the diagnostic IDs 0x3C, 0x3D)."""
    s = 0 if (p & 0x3F) in (0x3C, 0x3D) else p
    for byte in data:
        s += byte
        if s > 255:
            s -= 255
    return ~s & 0xFF


def response_words(p, data):
    """TX words for lin.pasm: [7:0] ~byte, [8] last; the checksum appended."""
    out = list(data) + [checksum(p, data)]
    return [(~v & 0xFF) | int(i == len(out) - 1) << 8 for i, v in enumerate(out)]


def header_word(p):
    return 0x55 | p << 8


# ----- the commander -----

class LinCommander:
    """A LIN commander (master) on an open-drain GPIO. `bit` is clocks per
    bit. Give it frames with run(); each frame is a dict:
      pid:  the PID byte to send (may be deliberately wrong)
      data: if present the commander publishes this response itself
      len:  the data length a responder should send (default 8)
      bit:  this frame's bit time (default `bit`), to test clock tolerance
      sync: the sync byte (default 0x55)
      cut:  a header cut short: stop after the break delimiter, or after
            the sync byte if `cut_after_sync`, and stay idle `cut` bits
    Results go to `results` (dicts with the bytes seen after the header).
    `tol` is the allowed relative timing error of a responder's bit edges
    (0: every edge within 1 clock of the commander's own bit grid)."""

    def __init__(self, pin, bit, tol=0.0, gap_bits=10):
        self.pin, self.bit, self.tol, self.gap_bits = pin, bit, tol, gap_bits
        self.queue, self.results, self.errors = [], [], []
        self.t = 0
        self.busy = False
        self._gen = self._run()
        self._drive = next(self._gen)

    @property
    def idle(self):
        return not self.queue and not self.busy

    def run(self, frames):
        self.queue += frames

    def step(self, wires):
        self._drive = self._gen.send(wire_bit(wires, self.pin))
        self.t += 1
        return self._drive << self.pin

    # generator protocol: `v = yield d` drives d (1 = dominant) for this
    # clock; v is the wire on the next clock, at time self.t.

    def _hold(self, low, n):
        clash = False
        for _ in range(n):
            v = yield low
            if not low and not v and not clash:
                clash = True
                self.errors.append(f"bus dominant while the commander sends recessive, t={self.t}")

    def _send_byte(self, byte, bit):
        for v in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
            yield from self._hold(1 - v, bit)

    def _recv_byte(self, bit, deadline):
        """Receive one UART byte; None if no start bit before `deadline`."""
        v = yield 0
        while v:
            if self.t >= deadline:
                return None
            v = yield 0
        t0, prev = self.t, 0
        samples = {round((k + 0.5) * bit): k for k in range(10)}
        got = [0] * 10
        while self.t - t0 < round(9.5 * bit):
            v = yield 0
            d = self.t - t0
            if v != prev:
                k = round(d / bit)
                if abs(d - k * bit) > 1 + self.tol * d:
                    self.errors.append(f"bit edge {d} clocks after the start bit (bit = {bit}), t={self.t}")
                prev = v
            if d in samples:
                got[samples[d]] = v
        if got[0] != 0 or got[9] != 1:
            self.errors.append(f"framing error (start {got[0]}, stop {got[9]}) at t={t0}")
        return sum(b << i for i, b in enumerate(got[1:9]))

    def _frame(self, f):
        bit = f.get("bit", self.bit)
        p = f["pid"]
        t_start = self.t
        yield from self._hold(1, 13 * bit)         # break
        yield from self._hold(0, bit)              # break delimiter
        res = {"pid": p, "bytes": []}
        if "cut" in f and not f.get("cut_after_sync"):
            yield from self._hold(0, f["cut"] * bit)
            self.results.append(res)
            return
        yield from self._send_byte(f.get("sync", 0x55), bit)
        if "cut" in f:
            yield from self._hold(0, f["cut"] * bit)
            self.results.append(res)
            return
        yield from self._send_byte(p, bit)
        if "data" in f:                            # the commander publishes
            for byte in list(f["data"]) + [checksum(p, f["data"])]:
                yield from self._send_byte(byte, bit)
            res["bytes"] = list(f["data"]) + [checksum(p, f["data"])]
        else:
            n = f.get("len", 8)
            limit = math.ceil(1.4 * (34 + 10 * (n + 1)) * bit)   # T_FRAME_MAX
            deadline = t_start + limit
            while True:
                byte = yield from self._recv_byte(bit, deadline)
                if byte is None:
                    break
                res["bytes"].append(byte)
                res["end"] = self.t + bit // 2 - t_start       # end of the stop bit
            if res["bytes"]:
                if res["end"] > limit:
                    self.errors.append(f"frame took {res['end']} clocks, limit {limit}")
                if len(res["bytes"]) != n + 1:
                    self.errors.append(f"PID {p:#04x}: {len(res['bytes'])} bytes, expected {n + 1}")
                elif res["bytes"][-1] != checksum(p, res["bytes"][:-1]):
                    self.errors.append(f"PID {p:#04x}: bad checksum")
        self.results.append(res)
        yield from self._hold(0, self.gap_bits * bit)

    def _run(self):
        while True:
            if not self.queue:
                yield 0
                continue
            self.busy = True
            f = self.queue.pop(0)
            yield from self._frame(f)
            self.busy = False


# ----- scenarios -----

NODE_ID = 0x10              # the ID this node publishes
NODE_PID = pid(NODE_ID)     # 0x50


def lin_cfg(answer_pid):
    return EngineConfig(clkdiv=LIN_DIV, out_base=LIN_PIN, set_base=LIN_PIN, in_base=LIN_PIN,
                        jmp_pin=LIN_PIN, set_count=1, out_right=True, in_right=True,
                        timeout=BREAK_TICKS, y=header_word(answer_pid))


async def lin_setup(b, cmd):
    b.gpio(cmd)
    await b.setup(0, program("lin"), 0, lin_cfg(NODE_PID))
    await b.start(1)


async def lin_load(b, data, addr=0):
    """Put the node's next response in the packet RAM and point the DMA at it."""
    words = response_words(NODE_PID, data)
    await b.ram_write(addr, words)
    await b.dma(0, addr, len(words))


async def lin_frames(b, cmd, frames):
    first = len(cmd.results)
    cmd.run(frames)
    await b.run_until(lambda: cmd.idle, limit=200_000)
    return cmd.results[first:]


async def lin(b):
    """A schedule of headers: the node answers only its own PID, with its
    data and a correct enhanced checksum; it ignores the same ID with a bad
    parity bit, a frame the commander publishes itself (with 0x00 data bytes
    that are 9 bits low, almost a break), and an ID nobody publishes. Then a
    new 8-byte response, and silence when the host has loaded nothing."""
    cmd = LinCommander(LIN_PIN, LIN_BIT)
    await lin_setup(b, cmd)
    data_a = [0x12, 0x00, 0xFF, 0x80]
    await lin_load(b, data_a)
    bad_pid = NODE_PID ^ 0x80                       # ID 0x10 with P1 flipped
    assert not pid_ok(bad_pid)
    other = [0x00, 0x00, 0x5A, 0xFF]
    frames = [{"pid": bad_pid, "len": 4},           # first, while the response is loaded
              {"pid": pid(0x22), "data": other},
              {"pid": pid(0x23), "len": 2},
              {"pid": NODE_PID, "len": 4}]
    res = await lin_frames(b, cmd, frames)
    assert res[0]["bytes"] == [], "answered a PID with bad parity"
    assert res[1]["bytes"] == other + [checksum(pid(0x22), other)]
    assert res[2]["bytes"] == [], "answered someone else's ID"
    assert res[3]["bytes"] == data_a + [checksum(NODE_PID, data_a)], res[3]
    assert res[3]["bytes"][-1] == 0x1D, hex(res[3]["bytes"][-1])   # worked by hand
    logged = await b.drain(0, 4)
    assert logged == [header_word(f["pid"]) for f in frames], [hex(w) for w in logged]

    data_b = [0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF]       # 8 bytes, the maximum
    await lin_load(b, data_b, addr=16)
    res = await lin_frames(b, cmd, [{"pid": NODE_PID, "len": 8}])
    assert res[0]["bytes"] == data_b + [checksum(NODE_PID, data_b)], res[0]

    res = await lin_frames(b, cmd, [{"pid": NODE_PID, "len": 8}])   # nothing loaded
    assert res[0]["bytes"] == [], "answered with no data loaded"
    assert await b.drain(0, 2) == [header_word(NODE_PID)] * 2
    assert not cmd.errors, cmd.errors


async def lin_clock_tolerance(b):
    """The commander's clock 1.6% slow, then 1.6% fast (LIN allows 2%
    between a commander and a responder without baud sync): headers are
    still read and the responses still land within the tolerance."""
    cmd = LinCommander(LIN_PIN, LIN_BIT, tol=0.02)
    await lin_setup(b, cmd)
    for k, bit in enumerate([LIN_BIT + 1, LIN_BIT - 1]):
        data = [0x3C ^ k, 0xA5, 0x00]
        await lin_load(b, data, addr=8 * k)
        res = await lin_frames(b, cmd, [{"pid": NODE_PID, "len": 3, "bit": bit}])
        assert res[0]["bytes"] == data + [checksum(NODE_PID, data)], (bit, res[0])
    assert not cmd.errors, cmd.errors


async def lin_bad_headers(b):
    """Broken headers: one cut short after the break delimiter (the node is
    then waiting for a sync byte when the next break comes, and must still
    read that header), one with a wrong sync byte, and one cut after the
    sync byte with the next break where the PID should be (the node must
    see the break in what looked like a PID byte). Only good headers get
    the response."""
    cmd = LinCommander(LIN_PIN, LIN_BIT)
    await lin_setup(b, cmd)
    data = [0x42, 0x24]
    await lin_load(b, data)
    res = await lin_frames(b, cmd, [{"pid": NODE_PID, "cut": 3},
                                    {"pid": NODE_PID, "sync": 0x54, "len": 2},
                                    {"pid": NODE_PID, "len": 2}])
    assert res[1]["bytes"] == [], "answered a header with a bad sync byte"
    assert res[2]["bytes"] == data + [checksum(NODE_PID, data)], res[2]
    assert await b.drain(0, 2) == [0x54 | NODE_PID << 8, header_word(NODE_PID)]
    await lin_load(b, data[::-1], addr=8)
    res = await lin_frames(b, cmd, [{"pid": NODE_PID, "cut": 0, "cut_after_sync": True},
                                    {"pid": NODE_PID, "len": 2}])
    assert res[1]["bytes"] == data[::-1] + [checksum(NODE_PID, data[::-1])], res[1]
    assert await b.drain(0, 1) == [header_word(NODE_PID)]
    assert not cmd.errors, cmd.errors


SCENARIOS = [lin, lin_clock_tolerance, lin_bad_headers]
