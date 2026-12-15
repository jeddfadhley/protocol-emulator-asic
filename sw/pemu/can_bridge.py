"""CAN in, UART out, with no host after setup: engine 0 runs can_bridge_rx
(the CAN receiver on the line decoder; it acknowledges every good data
frame, standard or extended), engine 1 runs uart_tx_bridge, and each
frame's bytes pass through the packet RAM (docs/can-uart-bridge.md). Both
programs are in sw/programs/added/: written after the counted runs, so not
among the 72 shipped programs the headline numbers count.

Runs on any bench (Python model, RTL, or the board through pemu.fpga). The
latency of every frame is measured from the falling edge of Chronium's own
ACK on TXD (the start of the ACK slot) to the falling edge of the first UART
start bit of that frame's record. Both are output pins, so on a board their
pad delays cancel.

UART record per frame (one byte per packet-RAM word; see the program):
    standard: ID[10:3], ID[2:0]|RTR|IDE, r0|DLC, data..., CRC[14:7], CRC[6:0], status
    extended: ID[28:21], ID[20:18]|SRR|IDE, ID[17:10], ID[9:2], ID[1:0]|RTR|r1,
              r0|DLC, data..., CRC[14:7], CRC[6:0], status
with min(DLC, 8) data bytes and status 0xFF (acknowledged) or 0xFE (an
error; the record is then shorter or longer). The line idles between
records.
"""

import random

from . import can
from .dmx_bridge import JUNK, PAD, LineRecorder, RestartWatch
from .host import EngineConfig, ext_writes
from .model import A_PIN_OE, A_PIN_SET
from .scenarios import program

CLOCK = 50_000_000
TXD = 4             # JA7, uio[4] (push-pull; recessive = high): as pemu.can_peer
RXD = 11            # JC3, ui_in[3]
UART = 13           # JB8, uo_out[5]
RX_BIT, RX_EVT = 12, 14
NRZ = 0
TICKS_PER_BIT = 50  # can_bridge_rx: one CAN bit is 50 engine ticks
RATES = (1_000_000, 500_000, 250_000, 125_000)
UART_DIV = 3        # uart_tx_bridge: 8 ticks a bit; CLKDIV 3 = 1.5625 Mbaud at 50 MHz
STATUS_OK, STATUS_ERR = 0xFF, 0xFE

# Ticks of can_bridge_rx from the `set pins, 0` that starts the ACK slot to
# the `set flag` that rings the doorbell: 32 + 17 (the ACK slot), 1 release,
# 2 status, 5 pads, 3 parity.
RX_TICKS = 60
# Ticks of uart_tx_bridge from the `wait` that sees the flag to the
# `set pins, 0` of the first start bit: nop/jmp, 4 pulls (pads), pull, set.
TX_TICKS = 7
# Ticks from the start bit of a record's last byte to the start bit of the
# next record when the next doorbell is already waiting: 72 (start + 8 data
# bits), 5 + 3 (stop bit, the status test, jmp next), 3 (parity), 1 (wait),
# then the 6 ticks to the `set pins, 0` (TX_TICKS - 1).
TX_TURN = 90


def rx_clkdiv(rate, clock=CLOCK):
    div = clock / (rate * TICKS_PER_BIT)
    if abs(div - round(div)) > 1e-9 or div < 1:
        raise ValueError(f"{rate} bit/s needs {clock} / ({TICKS_PER_BIT} x rate) to be a whole number")
    return round(div) - 1


def bitinc(rate, clock=CLOCK):
    return round(65536 * rate / clock)


def baud(div=UART_DIV, clock=CLOCK):
    return clock / (8 * (div + 1))


def latency_window(rate=500_000, uart_div=UART_DIV, clock=CLOCK):
    """Clocks from the ACK's falling edge on TXD to the first UART start
    bit edge, on the bench and on a board (both are output pins; the same
    clock edge convention on both). RX_TICKS of the receiver's clock, one
    clock for the transmitter to see the flag, 0..uart_div for its next
    tick, then TX_TICKS of its clock."""
    lo = RX_TICKS * (rx_clkdiv(rate, clock) + 1) + 1 + TX_TICKS * (uart_div + 1)
    return lo, lo + uart_div


# ----- frames -----

def _bits(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


class Frame:
    """A CAN data frame: ident (11 or 29 bits), data (0-8 bytes), dlc (by
    default len(data); 9-15 also carry 8 bytes), and bad_crc to flip the
    CRC's last bit."""

    def __init__(self, ident, data=b"", ext=False, dlc=None, bad_crc=False, rtr=False):
        data = bytes(data)
        self.ident, self.data, self.ext, self.bad_crc, self.rtr = ident, data, ext, bad_crc, rtr
        self.dlc = len(data) if dlc is None else dlc
        if not 0 <= ident < (1 << (29 if ext else 11)):
            raise ValueError("ident")
        if len(data) != (0 if rtr else min(self.dlc, 8)) or not 0 <= self.dlc <= 15:
            raise ValueError("dlc")

    @property
    def good(self):
        """A frame the bridge acknowledges and forwards: an intact data frame."""
        return not (self.bad_crc or self.rtr)

    def key(self):
        return (self.ident, self.ext, self.dlc, self.data)

    def __repr__(self):
        return (f"{self.ident:0{8 if self.ext else 3}X}{'x' if self.ext else ''}"
                f"[{self.dlc}]#{'R' if self.rtr else self.data.hex()}" + (" badcrc" if self.bad_crc else ""))

    def fields(self):
        """Unstuffed SOF .. CRC."""
        if self.ext:
            b = [0] + _bits(self.ident >> 18, 11) + [1, 1] + _bits(self.ident & 0x3FFFF, 18) \
                + [int(self.rtr), 0, 0]
        else:
            b = [0] + _bits(self.ident, 11) + [int(self.rtr), 0, 0]
        b += _bits(self.dlc, 4)
        for x in self.data:
            b += _bits(x, 8)
        return b + _bits(can.crc15(b) ^ int(self.bad_crc), 15)

    def crc(self):
        return can.crc15(self.fields()[:-15])

    def record(self, status=STATUS_OK):
        """The UART bytes the bridge sends for this frame."""
        crc = self.crc()
        if self.ext:
            i = self.ident
            head = [i >> 21, (i >> 18 & 7) << 2 | 0b11, i >> 10 & 0xFF, i >> 2 & 0xFF, (i & 3) << 2]
        else:
            head = [self.ident >> 3, (self.ident & 7) << 2]
        return head + [self.dlc] + list(self.data) + [crc >> 7, crc & 0x7F, status]


def parse_record(rec):
    """UART record bytes -> dict(ident, ext, rtr, dlc, data, crc, crc_ok,
    status), or None if the record is not a whole data frame."""
    if len(rec) < 6 or rec[-1] not in (STATUS_OK, STATUS_ERR):
        return None
    ext = rec[1] & 1
    k = 5 if ext else 2
    if len(rec) <= k:
        return None
    dlc = rec[k] & 15
    n = min(dlc, 8)
    if len(rec) != k + 1 + n + 3 or any(x > 0xFF for x in rec):
        return None
    if ext:
        ident = rec[0] << 21 | (rec[1] >> 2 & 7) << 18 | rec[2] << 10 | rec[3] << 2 | (rec[4] >> 2 & 3)
        rtr = rec[4] >> 1 & 1
    else:
        ident = rec[0] << 3 | (rec[1] >> 2 & 7)
        rtr = rec[1] >> 1 & 1
    data = bytes(rec[k + 1:k + 1 + n])
    crc = rec[-3] << 7 | rec[-2]
    f = Frame(ident, data, bool(ext), dlc)
    return {"ident": ident, "ext": bool(ext), "rtr": rtr, "dlc": dlc, "data": data, "crc": crc,
            "crc_ok": crc == f.crc() and rec[k] >> 4 == 0, "status": rec[-1], "frame": f}


def random_frames(rng, n, ext_share=0.3, dlc_hi=8, bad_share=0.0):
    """n frames: random IDs (never 0x7F0-0x7FF, which ISO 11898-1 forbids),
    DLC 0-8 (or up to dlc_hi), data chosen to stuff hard about half the
    time (runs of 0x00 / 0xFF / 0x0F...)."""
    out = []
    for _ in range(n):
        ext = rng.random() < ext_share
        ident = rng.randrange(1 << 29) if ext else rng.choice(
            [rng.randrange(0x7F0), 0x000, 0x7EF, 0x555, 0x2AA])
        if ext and (ident >> 18) & 0x7F0 == 0x7F0:
            ident &= ~(1 << 28)
        dlc = rng.randint(0, dlc_hi)
        n_bytes = min(dlc, 8)
        if rng.random() < 0.5:
            data = bytes(rng.choice([0x00, 0xFF, 0x0F, 0xF0, 0x80, 0x01, 0x7F]) for _ in range(n_bytes))
        else:
            data = bytes(rng.randrange(256) for _ in range(n_bytes))
        out.append(Frame(ident, data, ext, dlc, bad_crc=rng.random() < bad_share))
    return out


# ----- the other CAN node -----

class CanSender:
    """A CAN controller that sends `frames` once each (as the Blue Pill's
    STM32_CAN examples do: no automatic retransmission), on ui_in[RXD - 8].
    The bus is the wired-AND of this node and Chronium's TXD. Its bit time
    is `bit` clocks (a float: a clock error), it samples each bit at `sp`
    of the bit, checks every bit it sent (a dominant bit where it sent
    recessive, outside the ACK slot, is a bit error: an ACK that starts
    early or ends late shows here), and records the ACK slot. With no ACK it
    sends an error flag (6 dominant bits) and the 8-bit error delimiter.
    `gaps[k]` is the idle time in bits after frame k's intermission."""

    def __init__(self, frames, bit, gaps, lead=200, sp=0.75):
        self.frames, self.B, self.gaps, self.sp = list(frames), bit, list(gaps), sp
        self.t, self.level, self.txd_prev = 0, 1, 1
        self.k, self.start = 0, float(lead)
        self.acked, self.errors, self.ack_edge = [], [], []   # per frame
        self.ack_slot = []      # clock at which each frame's ACK slot starts
        self.sof = []
        self._load()

    def _load(self):
        if self.k >= len(self.frames):
            self.levels = None
            return
        body = can.stuff(self.frames[self.k].fields())
        self.ack_idx = len(body) + 1
        self.levels = body + [1, 1, 1] + [1] * 7 + [1] * 3
        self.next_sample = 0
        self.sof.append(round(self.start))
        self.ack_slot.append(self.start + self.ack_idx * self.B)
        self.ack_edge.append(None)
        self.acked.append(None)

    def step(self, wires):
        t = self.t
        self.t += 1
        txd = (wires >> TXD) & 1
        if self.levels is None:
            self.txd_prev = txd
            return txd
        k = int((t - self.start) // self.B) if t >= self.start else -1
        if 0 <= k < len(self.levels):
            self.level = self.levels[k]
        else:
            self.level = 1
        bus = self.level & txd
        if txd == 0 and self.txd_prev == 1 and k >= 0 and self.ack_edge[-1] is None:
            self.ack_edge[-1] = t
        self.txd_prev = txd
        if k >= 0 and self.next_sample < len(self.levels) and \
                t >= self.start + (self.next_sample + self.sp) * self.B:
            i = self.next_sample
            self.next_sample += 1
            sent = self.levels[i]
            if i == self.ack_idx:
                self.acked[-1] = bus == 0
                if bus == 1:       # ACK error: error flag from the next bit, then the delimiter
                    self.levels = self.levels[:i + 1] + [0] * 6 + [1] * 8 + [1] * 3
            elif bus != sent:
                self.errors.append((self.k, i, f"bit {i}: sent {sent}, bus {bus}"))
        if k >= len(self.levels):
            self.start += len(self.levels) * self.B + self.gaps[self.k] * self.B
            self.k += 1
            self._load()
        return bus

    @property
    def done(self):
        return self.levels is None


# ----- UART -----

def level_at(changes, t, initial=1):
    lv = initial
    for tc, v in changes:
        if tc > t:
            break
        lv = v
    return lv


def uart_bytes(changes, div=UART_DIV):
    """8N1 bytes on a line from its changes [(clock, level)], read in the
    middle of each bit: [(start-bit edge clock, byte)]. Raises on a bad
    stop bit."""
    L = 8 * (div + 1)
    out, i, n = [], 0, len(changes)
    idle_until = -1
    while i < n:
        t, v = changes[i]
        if v != 0 or t < idle_until:
            i += 1
            continue
        b = 0
        for j in range(8):
            b |= level_at(changes, t + L * (j + 1) + L // 2) << j
        if level_at(changes, t + 9 * L + L // 2) != 1:
            raise AssertionError(f"stop bit low in the byte starting at {t}")
        out.append((t, b))
        idle_until = t + 9 * L + L // 2
        i += 1
    return out


def records(byte_list, div=UART_DIV, gap_bits=15):
    """Split UART bytes into records: [(first start-bit clock, [bytes])].
    Bytes are first grouped at idle gaps longer than gap_bits bit times;
    inside a group, each record's length follows from its own IDE and DLC
    bytes (the frames can come closer than the gap). A group that does not
    parse that way is kept as one record (an error record)."""
    L = 8 * (div + 1)
    groups = []
    for t, b in byte_list:
        if groups and t - groups[-1][-1][0] <= (10 + gap_bits) * L:
            groups[-1].append((t, b))
        else:
            groups.append([(t, b)])
    out = []
    for g in groups:
        i = 0
        while i < len(g):
            n = record_length([b for _, b in g[i:]])
            if n is None:
                out.append((g[i][0], [b for _, b in g[i:]]))
                break
            out.append((g[i][0], [b for _, b in g[i:i + n]]))
            i += n
    return out


def record_length(bs):
    """The length of the record at the start of bs from its own header, if
    that many bytes are there and the last is a status byte."""
    if len(bs) < 2:
        return None
    k = 5 if bs[1] & 1 else 2
    if len(bs) <= k:
        return None
    n = k + 1 + min(bs[k] & 15, 8) + 3
    return n if len(bs) >= n and bs[n - 1] in (STATUS_OK, STATUS_ERR) else None


# ----- setup and run -----

def rx_cfg(rate, clock=CLOCK):
    return EngineConfig(clkdiv=rx_clkdiv(rate, clock), set_base=TXD, set_count=1, in_base=RX_BIT,
                        jmp_pin=RX_EVT, autopush=True, push_thresh=8, crc_in=True,
                        crc_poly=can.CRC15_POLY << 1)


def tx_cfg(uart_div=UART_DIV):
    return EngineConfig(clkdiv=uart_div, out_base=UART, set_base=UART, set_count=1, out_right=True)


def linecfg():
    # RX_PIN = RXD, EN, NRZ, STUFF 5, SYNC_FALL (docs/isa.md, the line decoder)
    return (RXD & 15) | 1 << 4 | NRZ << 5 | 5 << 8 | 1 << 13


async def setup(b, rate=500_000, uart_div=UART_DIV, base=0, junk=True, clock=CLOCK):
    """Load both engines, the line decoder, the ring (junk, then 4 pads at
    BASE), both DMA channels, and start. Nothing else touches the chip."""
    await b.write(A_PIN_SET, 1 << TXD | 1 << UART)      # recessive TXD, idle UART, before the pins drive
    await b.write(A_PIN_OE, 1 << TXD)
    await b.setup(0, program("added/can_bridge_rx"), 0, rx_cfg(rate, clock))
    cfg = linecfg()
    await b.apply(ext_writes(0, {1: bitinc(rate, clock), 2: 0xC0, 0: cfg & ~0x10})
                  + ext_writes(0, {0: cfg}))
    await b.setup(1, program("added/uart_tx_bridge"), 0, tx_cfg(uart_div))
    if junk:
        start = (base + 4) % 1024
        n = 1020 if junk is True else junk
        await b.ram_write(start, [JUNK | ((start + i) % 1024) for i in range(n)])
    await b.ram_write(base, [PAD] * 4)
    await b.dma_wide(1, base, 0x7FF)
    await b.dma_wide(0, (base + 4) % 1024, 0x7FF, rx=True)
    await b.run(40)
    watch = b.monitor(RestartWatch(b)) if hasattr(b, "monitor") else None
    await b.start(3)
    return watch


async def run(b, frames, rate=500_000, uart_div=UART_DIV, gaps=None, ppm=0.0, sp=0.75, base=0,
              junk=True, trace=None, align=60, lead=300):
    """Set up, then send `frames` from the other node, starting `align`
    clocks after the engines restart (so the model and the RTL can be
    compared clock for clock). Returns (sender, uart recorder, txd recorder)."""
    watch = await setup(b, rate, uart_div, base, junk)
    if watch.probe is not None:
        await b.run_until(lambda: watch.at is not None, 10_000)
        assert watch.t - watch.at <= align, (watch.t, watch.at)
        await b.run(align - (watch.t - watch.at))
    bit = CLOCK / rate * (1 + ppm * 1e-6)
    gaps = gaps if gaps is not None else [0] * len(frames)
    src = CanSender(frames, bit, gaps, lead=lead, sp=sp)
    src.aligned = watch.probe is not None
    b.ui(src, RXD - 8)
    uart = b.monitor(LineRecorder(UART))
    txd = b.monitor(LineRecorder(TXD))
    if trace is not None:
        b.monitor(trace)
    longest = 160 * bit
    await b.run_until(lambda: src.done, int(lead + len(frames) * (longest + 40 * bit) + sum(gaps) * bit))
    await b.run(int(20 * 8 * (uart_div + 1) * 10 + 20 * bit))
    return src, uart, txd


def check(src, uart, txd, frames, uart_div=UART_DIV, rate=500_000):
    """Every good frame was acknowledged once and its UART record is the
    expected one, byte for byte (its CRC rechecked from the record); every
    bad-CRC frame was not acknowledged and its record ends in 0xFE. Returns
    [(latency in clocks, busy)] for the acknowledged frames: busy means the
    transmitter was still sending the previous record, and then this one
    must start exactly TX_TURN ticks after the previous record's last byte."""
    assert not src.errors, src.errors[:5]
    want_ack = [f.good for f in frames]
    assert src.acked == want_ack, (src.acked, want_ack)
    byte_list = uart_bytes(uart.changes, uart_div)
    recs = records(byte_list, uart_div)
    assert len(recs) == len(frames), (len(recs), len(frames), recs[:3])
    falls = [t for t, v in txd.changes if v == 0]
    assert len(falls) == sum(want_ack), (len(falls), sum(want_ack))
    lo, hi = latency_window(rate, uart_div)
    out, j, prev_last, idx = [], 0, None, 0
    for k, (f, (t, rec)) in enumerate(zip(frames, recs)):
        if not f.good:
            assert rec[-1] == STATUS_ERR, (k, f, rec)
        else:
            assert rec == f.record(), (k, f, rec, f.record())
            p = parse_record(rec)
            assert p and p["crc_ok"] and p["frame"].key() == f.key(), (k, f, p)
            lat = t - falls[j]
            j += 1
            busy = prev_last is not None and t - prev_last == TX_TURN * (uart_div + 1) and lat > hi
            assert busy or lo <= lat <= hi, (k, f, lat, lo, hi)
            out.append((lat, busy))
        idx += len(rec)
        prev_last = byte_list[idx - 1][0]
    return out


def ack_offsets(src):
    """Clocks from the start of each ACK slot (the sender's bit grid) to
    Chronium's ACK edge as the sender sees it."""
    return [e - s for e, s in zip(src.ack_edge, src.ack_slot) if e is not None]


def random_case(seed, n, rate=None):
    rng = random.Random(f"can-uart-{seed}")
    rate = rate or rng.choice([1_000_000, 500_000, 250_000])
    frames = random_frames(rng, n)
    gaps = [rng.choice([0, 0, rng.randint(0, 40)]) for _ in frames]
    ppm = rng.uniform(-1500, 1500)
    return rng, rate, frames, gaps, ppm, rng.randrange(1024)


async def case_on(b, seed, n, rate=None):
    """Random case `seed` (n frames) on bench b, checked. On the RTL (the
    restart pulse visible), the same case also runs on a fresh model and
    the UART and TXD lines must be equal, change for change, to the clock.
    Returns (rate, latencies, matched the model)."""
    from .bench import ModelBench
    rng, rate, frames, gaps, ppm, base = random_case(seed, n, rate)
    junk = sum(len(f.record()) + 8 for f in frames) + 16
    src, uart, txd = await run(b, frames, rate, gaps=gaps, ppm=ppm, base=base, junk=junk)
    lat = check(src, uart, txd, frames, rate=rate)
    if not hasattr(b, "core") and src.aligned:
        m = ModelBench()
        src2, uart2, txd2 = await run(m, frames, rate, gaps=gaps, ppm=ppm, base=base, junk=junk)
        assert uart.changes == uart2.changes, (uart.changes[:8], uart2.changes[:8])
        assert txd.changes == txd2.changes, (txd.changes[:8], txd2.changes[:8])
        return rate, lat, True
    return rate, lat, False


# ----- sigrok: the bus and the UART line read by sigrok's own decoders -----

def sigrok_decode(samples, samplerate, rxd_bit, uart_bit, rate, baud_rate):
    """Decode the CAN bus (as Chronium's RXD sees it) with sigrok's `can`
    decoder and the UART pin with its `uart` decoder, both unmodified
    (pemu.sigrok). Returns (can frames, uart bytes, problems):
    can frames [(sof sample, ext, ident, dlc, data, acked)], uart bytes
    [(start-bit sample, byte)], problems [(sample, decoder, text)]."""
    from . import sigrok
    r = sigrok.decode("can", samples, {"can_rx": rxd_bit}, samplerate,
                      {"nominal_bitrate": rate, "sample_point": 75.0})
    acks = [(ss, d[1][0]) for ss, es, name, kind, d in r if kind == "ann" and d[0] == "ack-slot"]
    frames = []
    for ss, es, name, kind, d in r:
        if kind == "python":
            ftype, fullid, rtr, dlc, data = d
            ack = [a for s_, a in acks if ss <= s_ <= es]
            frames.append((ss, ftype == "extended", fullid, dlc, bytes(data),
                           bool(ack) and ack[-1] == "ACK slot: ACK"))
    problems = [(ss, "can", d[1][0]) for ss, es, name, kind, d in r
                if kind == "ann" and d[0] in ("warnings", "warning")]
    u = sigrok.decode("uart", samples, {"rx": uart_bit}, samplerate,
                      {"baudrate": baud_rate, "format": "hex"})
    ubytes = []
    for ss, es, name, kind, d in u:
        if kind == "python" and d[0] == "FRAME":
            value, valid = d[2]
            if not valid:
                problems.append((ss, "uart", f"bad frame {value:#x}"))
            ubytes.append((ss, value))
        elif kind == "ann" and d[0] in ("rx-warning", "rx-parity-err"):
            problems.append((ss, "uart", d[1][0]))
    return frames, ubytes, problems


def judge(can_frames, ubytes, samplerate, uart_div=UART_DIV, clock=CLOCK, want=None, end=None):
    """Match sigrok's CAN frames with sigrok's UART records: each
    acknowledged CAN data frame must have one record with the same ID,
    format, DLC and data, a CRC that checks and status 0xFF, in order.
    `want` (Frames), if given, must equal the acknowledged CAN frames.
    A frame without a record that starts in the last millisecond before
    sample `end` (the capture's end) is marked cut, not a mismatch.
    Returns a dict with per-frame rows and the counts."""
    scale = samplerate / clock
    recs = [(t * scale, rec) for t, rec in records([(ss / scale, b) for ss, b in ubytes], uart_div)]
    ok_recs = [(t, rec, parse_record(rec)) for t, rec in recs]
    acked = [f for f in can_frames if f[5]]
    good_recs = [(t, rec, p) for t, rec, p in ok_recs if p and p["status"] == STATUS_OK]
    # Each acknowledged frame takes the first unused good record that
    # starts after its SOF (a record of a frame the capture cut at its
    # start comes before every decoded SOF and is left over).
    rows, used, r = [], set(), 0
    for f in acked:
        ss, ext, ident, dlc, data, _ = f
        row = {"sof_s": ss / samplerate, "ext": ext, "id": ident, "dlc": dlc, "data": data.hex()}
        while r < len(good_recs) and good_recs[r][0] <= ss:
            r += 1
        if r < len(good_recs):
            t, rec, p = good_recs[r]
            used.add(r)
            r += 1
            row["record"] = bytes(rec).hex()
            row["match"] = (p["ext"], p["ident"], p["dlc"], p["data"]) == (ext, ident, dlc, data) \
                and p["crc_ok"]
        else:
            row["record"], row["match"] = None, False
            row["cut"] = end is not None and (end - ss) / samplerate < 1e-3
        rows.append(row)
    res = {"can_frames": len(can_frames), "acked": len(acked), "records": len(recs),
           "good_records": len(good_recs), "rows": rows,
           "mismatches": sum(not r["match"] and not r.get("cut") for r in rows),
           "extra_records": sum(1 for i, (t, _, _) in enumerate(good_recs)
                                if i not in used and (not acked or t > acked[0][0])),
           "error_records": sum(1 for _, _, p in ok_recs if not p or p["status"] != STATUS_OK)}
    if want is not None:
        res["want_ok"] = [(f[1], f[2], f[3], f[4]) for f in acked] == \
            [(w.ext, w.ident, w.dlc, w.data) for w in want if w.good]
    return res


def capture_latencies(samples, samplerate, txd_bit, ubytes, rate, uart_div=UART_DIV, clock=CLOCK):
    """From a capture: for every falling edge on TXD (Chronium's ACK), the
    time from it to the first start bit of its UART record (seconds), and
    whether the UART was still busy with the previous record (this record
    then starts TX_TURN ticks after the previous record's last byte, within
    2 samples). ACKs and records are paired in order; records are found as
    in records()."""
    scale = samplerate / clock
    falls = [i for i in range(1, len(samples))
             if not (samples[i] >> txd_bit) & 1 and (samples[i - 1] >> txd_bit) & 1]
    clk = [(ss / scale, b) for ss, b in ubytes]
    recs, idx = [], 0
    for t, rec in records(clk, uart_div):
        recs.append((t * scale, clk[idx + len(rec) - 1][0] * scale))
        idx += len(rec)
    out, r = [], 0
    turn = TX_TURN * (uart_div + 1) * scale
    for f in falls:
        while r < len(recs) and recs[r][0] <= f:
            r += 1
        if r >= len(recs):
            break
        start = recs[r][0]
        busy = r > 0 and recs[r - 1][1] > f and abs(start - recs[r - 1][1] - turn) <= 2
        out.append(((start - f) / samplerate, busy))
        r += 1
    return out
