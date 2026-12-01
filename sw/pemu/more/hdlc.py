"""HDLC framing (ISO 13239): the bit-oriented synchronous framing under
X.25, ISDN, PPP over synchronous lines, Frame Relay and AX.25 packet radio.
Here on a clock + data line (NRZ, the clock from the transmitter).

    flag 0x7E | payload bytes | FCS (2 bytes) | flag 0x7E

Bytes go least significant bit first. Between the flags, after any five 1
bits in a row the transmitter inserts a 0 (bit stuffing), so six 1s in a
row only ever appear in a flag; seven or more 1s abort the frame. The FCS
is CRC-16/X.25: polynomial 0x1021 bit-reflected (0x8408), preset 0xFFFF,
inverted at the end, sent least significant bit first.

`hdlc_tx` (engine 0) does the flags, the stuffing and the FCS in firmware,
the FCS with the engine's CRC unit; the host only queues payload bytes.
`hdlc_rx` (engine 1) removes the stuffing, finds flags and aborts and
reports data bits as 2-bit symbols; the host assembles bytes and checks
the FCS (`rx_frames`).

The models are written from the spec, independently of the firmware:
`HdlcMonitor` watches CLK and DATA, checks the clock and the data timing,
finds flags by pattern, removes stuffing and checks every FCS;
`HdlcSource` is a remote transmitter with its own clock, which can also
send a frame with a corrupted bit or abort a frame.

Pins: hdlc_tx DATA = uo_out[1] (pin 9), CLK = uo_out[2] (pin 10);
hdlc_rx DATA = ui_in[1] (pin 9), CLK = ui_in[2] (pin 10).
"""

from ..host import EngineConfig, ctrl
from ..model import A_CTRL
from . import program

DATA = 9            # uo_out[1] / ui_in[1]
CLK = 10            # uo_out[2] / ui_in[2]
FLAG_FCS = 1 << 0   # event flag 0: hdlc_tx is sending the FCS
FLAG_DONE = 1 << 1  # event flag 1: hdlc_tx has finished a frame

TX_TICKS = 20       # hdlc_tx: ticks per bit
# Real speed at 50 MHz: CLKDIV = 0: 2.5 Mbit/s; 4: 500 kbit/s; 38: 64.1 kbit/s.
SIM_DIV = 0         # the simulations run hdlc_tx at 2.5 Mbit/s (real speed)
SIM_BIT = TX_TICKS * (SIM_DIV + 1)

SYM_DATA0, SYM_DATA1, SYM_FLAG, SYM_ABORT = 0, 1, 2, 3


def tx_cfg(clkdiv=SIM_DIV):
    return EngineConfig(clkdiv=clkdiv, out_base=DATA, set_base=DATA, set_count=1,
                        side_base=CLK, out_right=True, pull_thresh=16, crc_out=True,
                        crc_poly=0x1021, x=0x7E7E)


def rx_cfg(clkdiv=0):
    return EngineConfig(clkdiv=clkdiv, in_base=DATA, jmp_pin=DATA, in_right=True,
                        autopush=True, push_thresh=16)


# ----- host helpers (from the spec) -----

def fcs16(data):
    """CRC-16/X.25 (the HDLC FCS), reflected, as in RFC 1662."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


assert fcs16(b"123456789") == 0x906E          # the standard check value


def frame_bits(payload, flip=None):
    """The bits of one frame between its flags, stuffed: payload + FCS, LSB
    first. `flip` corrupts that payload bit after the FCS is computed."""
    fcs = fcs16(payload)
    raw = [(byte >> i) & 1 for byte in payload + bytes([fcs & 255, fcs >> 8]) for i in range(8)]
    if flip is not None:
        raw[flip] ^= 1
    out, ones = [], 0
    for b in raw:
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 5:
            out.append(0)
            ones = 0
    return out


FLAG_BITS = [0, 1, 1, 1, 1, 1, 1, 0]


def _bytes_ok(bits):
    """Bits (destuffed) between two flags: (payload, fcs_ok) or None."""
    if len(bits) < 24 or len(bits) % 8:          # at least 1 payload byte
        return None
    data = bytes(sum(bits[8 * k + i] << i for i in range(8)) for k in range(len(bits) // 8))
    return data[:-2], fcs16(data[:-2]) == data[-2] | data[-1] << 8


def tx_words(payload):
    return [b << 8 for b in payload]


def rx_symbols(words):
    """hdlc_rx words to the symbol stream (oldest first)."""
    return [(w >> (2 * k)) & 3 for w in words for k in range(8)]


def rx_frames(words):
    """Frames from hdlc_rx: [(payload, fcs_ok)], plus a list of events
    ('abort', 'bad length'). Data before the first flag is ignored."""
    frames, events, bits, hunting = [], [], [], True
    for s in rx_symbols(words):
        if s == SYM_FLAG:
            tail, body = bits[-6:], bits[:-6]
            if not hunting and tail == [0, 1, 1, 1, 1, 1] and body:
                r = _bytes_ok(body)
                if r is None:
                    events.append("bad length")
                else:
                    frames.append(r)
            bits, hunting = [], False
        elif s == SYM_ABORT:
            if not hunting:
                events.append("abort")
            bits, hunting = [], True
        else:
            bits.append(s)
    return frames, events


# ----- device models -----

class HdlcMonitor:
    """A spec HDLC receiver on a clock + data line (a monitor). Samples DATA
    on each rising CLK edge; a flag is the bit pattern 01111110; the bits
    between two flags are destuffed (a 0 after five 1s is removed) and must
    make whole bytes whose last two are the right FCS. Seven 1s are an
    abort. Also checks the clock: every period `period` clocks with
    `high` of them high, and DATA changes only while CLK is low and not
    within `setup` clocks before a rising edge."""

    def __init__(self, data_pin, clk_pin, period=None, high=None, setup=2):
        self.dp, self.cp = data_pin, clk_pin
        self.period, self.high, self.setup = period, high, setup
        self.frames, self.errors, self.aborts = [], [], 0
        self.raw = []
        self.last_flag = None           # index in raw just after the last flag
        self.t, self.pc, self.pd = 0, None, None
        self.rise = self.fall = None
        self.data_change = -10**9

    def step(self, wires):
        c, d = (wires >> self.cp) & 1, (wires >> self.dp) & 1
        t = self.t
        if self.pd is not None and d != self.pd:
            if c:
                self.errors.append(f"DATA changed while CLK high at {t}")
            self.data_change = t
        if self.pc == 0 and c == 1:
            if self.rise is not None and self.period and t - self.rise != self.period:
                self.errors.append(f"clock period {t - self.rise} at {t}")
            if self.fall is not None and self.high and t - self.fall != self.period - self.high:
                self.errors.append(f"clock low for {t - self.fall} at {t}")
            if t - self.data_change < self.setup:
                self.errors.append(f"DATA changed {t - self.data_change} clocks before the edge at {t}")
            self.rise = t
            self._bit(d)
        if self.pc == 1 and c == 0:
            self.fall = t
        self.pc, self.pd = c, d
        self.t += 1

    def _bit(self, b):
        self.raw.append(b)
        if self.raw[-8:] == FLAG_BITS:
            if self.last_flag is not None:
                seg = self.raw[self.last_flag:len(self.raw) - 8]
                if seg:
                    self._frame(seg)
            self.last_flag = len(self.raw)
        elif self.raw[-7:] == [1] * 7 and self.last_flag is not None:
            self.aborts += 1
            self.last_flag = None           # hunt for the next flag

    def _frame(self, seg):
        bits, ones, i = [], 0, 0
        while i < len(seg):
            b = seg[i]
            bits.append(b)
            ones = ones + 1 if b else 0
            if ones == 5:
                i += 1
                if i < len(seg) and seg[i] != 0:
                    self.errors.append("missing stuff bit")
                ones = 0
            i += 1
        r = _bytes_ok(bits)
        if r is None:
            self.errors.append(f"frame of {len(bits)} bits")
        else:
            self.frames.append(r)


class HdlcSource:
    """A remote HDLC transmitter on two ui pins (`ports()`: DATA, CLK),
    with its own bit clock of `bit` clocks (data changes on the falling
    edge, half way through the bit). Sends `fill` flags, then each item of
    `frames`: a payload, or (payload, flip) to corrupt bit `flip` after the
    FCS, or (payload, 'abort', n) to stop after n bits and send 8 ones (an
    abort). Flags separate frames. Starts when `go` is set."""

    def __init__(self, frames, bit, fill=3):
        self.go, self.done = False, False
        self.data, self.clk = 1, 1
        bits = FLAG_BITS * fill
        for f in frames:
            if isinstance(f, (bytes, bytearray)):
                bits += frame_bits(f)
            elif f[1] == "abort":
                bits += frame_bits(f[0])[:f[2]] + [1] * 8 + [0]   # 0: back to hunting
            else:
                bits += frame_bits(f[0], flip=f[1])
            bits += FLAG_BITS * 2
        self._plan = self._run(bits, bit)

    def _run(self, bits, bit):
        half = bit // 2
        for b in bits:
            for k in range(bit):
                yield b, int(k >= half)
        for _ in range(4 * bit):
            yield 1, 1
        self.done = True
        while True:
            yield 1, 1

    def step(self, wires):
        if self.go:
            self.data, self.clk = next(self._plan)
        return self.data

    def ports(self):
        src = self

        class Clk:
            def step(self, wires):
                return src.clk
        return [self, Clk()]


class Wire:
    """A cable from one of the chip's outputs to a ui input."""

    def __init__(self, pin):
        self.pin = pin

    def step(self, wires):
        return (wires >> self.pin) & 1


# ----- scenarios -----

TX_FRAMES = [b"PEMU HDLC",
             b"\xff\xff\xff",                       # 24 ones: a stuff bit after every five
             b"\x7e\x7e\x7e\x7e",                   # flags inside the data
             b"\x7c\x3e\x1f\xf8\x00\x01",           # runs of five and six 1s across bytes
             b"\x01"]


async def _tx_frames(b, frames, engine=0):
    """Send each frame from the packet RAM by DMA; wait for DONE before the next."""
    for payload in frames:
        await b.ram_write(0, tx_words(payload))
        await b.dma(engine, 0, len(payload))
        for _ in range(10_000):
            if (await b.flags()) & FLAG_DONE:
                break
        else:
            raise TimeoutError("hdlc_tx: no DONE")
        await b.flag_clr(FLAG_DONE)


async def hdlc_tx(b):
    """Five frames, chosen to force stuffing (0xFF, 0x7E, runs of five 1s
    across byte boundaries) and a 1-byte frame. A spec receiver on the pins
    finds every flag, removes the stuffing and checks each FCS; the clock is
    exactly 20 clocks (10 high) through stuff bits and byte boundaries, and
    DATA never changes near the rising edge. Flags fill the gaps."""
    mon = b.monitor(HdlcMonitor(DATA, CLK, period=SIM_BIT, high=SIM_BIT // 2,
                                setup=SIM_BIT // 2 - 2))
    await b.setup(0, program("hdlc_tx"), 0, tx_cfg())
    await b.start(1)
    await _tx_frames(b, TX_FRAMES)
    await b.run(40 * SIM_BIT)
    assert mon.frames == [(f, True) for f in TX_FRAMES], mon.frames
    assert not mon.errors and not mon.aborts, mon.errors[:5]
    stuffed = sum(len(frame_bits(f)) - 8 * (len(f) + 2) for f in TX_FRAMES)
    assert stuffed == 15, stuffed                    # the frames needed 15 stuff bits


async def _rx_run(b, frames, bit):
    src = HdlcSource(frames, bit)
    for port, pin in zip(src.ports(), (DATA, CLK)):
        b.ui(port, pin - 8)
    await b.setup(1, program("hdlc_rx"), 0, rx_cfg())
    await b.dma(1, 0, 120, rx=True)
    await b.start(2)
    src.go = True
    await b.run_until(lambda: src.done, limit=290_000)
    addr, _ = await b.dma_state(1)
    return rx_frames(await b.ram_read(0, addr))


async def hdlc_rx(b):
    """Receive from a spec transmitter with its own clock (27 clocks per
    bit): stuffing-heavy frames arrive intact; a frame with one corrupted bit
    fails the FCS; a frame aborted with seven 1s is reported as an abort and
    dropped; the frame after each is received normally."""
    frames = [b"\x7e\xff\x00", (b"PEMU RX", 13), b"\x7c\x3e\x1f\xf8",
              (b"aborted frame", "abort", 40), b"ok"]
    got, events = await _rx_run(b, frames, 27)
    bad = bytearray(b"PEMU RX")
    bad[1] ^= 1 << 5                                    # payload bit 13
    assert got == [(b"\x7e\xff\x00", True), (bytes(bad), False),
                   (b"\x7c\x3e\x1f\xf8", True), (b"ok", True)], got
    assert events == ["abort"], events


async def hdlc_rx_fast(b):
    """The fastest line hdlc_rx follows at CLKDIV 0: 10 clocks per bit
    (5 Mbit/s at 50 MHz), clock 5 high / 5 low, with stuffing-heavy frames."""
    frames = [b"\x7e\xff\x00", b"\xff" * 5, b"fast"]
    got, events = await _rx_run(b, frames, 10)
    assert got == [(f, True) for f in frames] and not events, (got, events)


async def hdlc_loopback(b):
    """hdlc_tx on engine 0 to hdlc_rx on engine 1 through a cable (DATA and
    CLK outputs wired to the inputs), both at CLKDIV 0 (2.5 Mbit/s): the
    host gets every frame back with a good FCS."""
    for pin in (DATA, CLK):
        b.ui(Wire(pin), pin - 8)
    await b.setup(0, program("hdlc_tx"), 0, tx_cfg())
    await b.setup(1, program("hdlc_rx"), 0, rx_cfg())
    await b.dma(1, 64, 64, rx=True)
    await b.write(A_CTRL, ctrl(enable=3, restart=3))
    frames = [b"loop", b"\xff" * 4, b"\x7e back \x7e"]
    await _tx_frames(b, frames)
    await b.run(40 * SIM_BIT)
    addr, _ = await b.dma_state(1)
    got, events = rx_frames(await b.ram_read(64, addr - 64))
    assert got == [(f, True) for f in frames], got
    assert not events, events


SCENARIOS = [hdlc_tx, hdlc_rx, hdlc_rx_fast, hdlc_loopback]
