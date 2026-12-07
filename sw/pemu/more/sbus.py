"""S.BUS: the serial link from a Futaba (or compatible) radio-control
receiver to a flight controller or servo board. PEMU is the side that
listens to the receiver.

S.BUS is an "upside-down" serial line: it rests LOW and every bit is
inverted. It runs at 100,000 bits a second, each byte framed as a start
bit, 8 data bits (least significant first), an even-parity bit and two
stop bits. Every 7 ms (or 14 ms) the receiver sends a 25-byte frame:

    0x0F | 22 bytes: 16 channels x 11 bits, packed LSB first | flags | 0x00

The flags byte holds digital channels 17 and 18 (bits 0 and 1), "frame
lost" (bit 2) and "failsafe" (bit 3). Channel values run 0-2047.

The firmware (sw/programs/sbus_rx.pasm) samples each byte, inverts it back,
checks the parity on the chip (the CRC unit acting as a 1-bit CRC) and
marks the first byte after an idle gap as a frame start. The host only
reassembles frames and unpacks the channels.

Real speed is CLKDIV = 49 at 50 MHz (10 ticks of 1 us per bit, exactly
100 kbaud); the `sbus_realspeed` scenario runs one frame that way. The
main scenario runs 10 times faster (CLKDIV = 4) to fit four frames, with
the frame period scaled the same way: the program's timing is all in
ticks, so this scales exactly.

The transmitter model is written from the S.BUS description: it packs
channels, computes even parity, inverts the line and sends frames on a
fixed period, and can corrupt a chosen byte's parity bit.
"""

from ..host import EngineConfig
from . import program

SBUS_PIN = 8                   # ui_in[0]
TICKS_PER_BIT = 10
REAL_CLKDIV = 49               # 1 us ticks at 50 MHz: 100 kbaud
GAP_TICKS = 300                # idle this long (2.5 bytes) = the next byte starts a frame

HEADER, FOOTER = 0x0F, 0x00
FLAG_CH17, FLAG_CH18, FLAG_LOST, FLAG_FAILSAFE = 1, 2, 4, 8

# bits of a word pushed by sbus_rx
W_PARITY_ERR, W_FRAME_START, W_STOP1, W_STOP2 = 1 << 9, 1 << 10, 1 << 11, 1 << 12


def pack_frame(channels, flags=0):
    """25 bytes from 16 channel values (0-2047) and the flags byte."""
    assert len(channels) == 16 and all(0 <= c <= 2047 for c in channels)
    acc = 0
    for i, c in enumerate(channels):
        acc |= c << (11 * i)
    return [HEADER] + [(acc >> (8 * i)) & 0xFF for i in range(22)] + [flags, FOOTER]


def unpack_frame(data):
    """(16 channels, flags) from 25 bytes; checks header and footer."""
    if len(data) != 25 or data[0] != HEADER or data[24] != FOOTER:
        raise ValueError(f"not an S.BUS frame: {data}")
    acc = 0
    for i, v in enumerate(data[1:23]):
        acc |= v << (8 * i)
    return [(acc >> (11 * i)) & 0x7FF for i in range(16)], data[23]


def even_parity(byte):
    return bin(byte).count("1") & 1          # the bit that makes the count even


class SbusTransmitter:
    """An S.BUS receiver's output pin (a ui_in device: returns the level).

    Idle LOW. Each byte: start, 8 data LSB first, even parity, 2 stops, all
    inverted on the wire, back to back. A frame starts every
    `period_bits` bit times. `bad_parity` holds (frame, byte) positions
    sent with the parity bit flipped. Silent (low) until `go` is set."""

    def __init__(self, frames, cycles_per_bit, period_bits=700, lead_bits=50, bad_parity=()):
        self.level = 0
        self.go, self.done = False, False
        self.plan = self._plan(frames, cycles_per_bit, period_bits, lead_bits, set(bad_parity))

    def _plan(self, frames, cpb, period, lead, bad):
        for _ in range(lead * cpb):
            yield 0
        for f, data in enumerate(frames):
            sent = 0
            for k, byte in enumerate(data):
                p = even_parity(byte) ^ ((f, k) in bad)
                bits = [0] + [(byte >> i) & 1 for i in range(8)] + [p, 1, 1]
                for bit in bits:
                    for _ in range(cpb):
                        yield 1 - bit                  # inverted line
                sent += len(bits)
            for _ in range((period - sent) * cpb):
                yield 0
        self.done = True
        while True:
            yield 0

    def step(self, wires):
        if self.go:
            self.level = next(self.plan)
        return self.level


def decode(words):
    """Split pushed words into frames at the frame-start marks. Returns a
    list of (bytes, errors): errors names each byte with a parity or
    framing error."""
    frames = []
    for w in words:
        if w & W_FRAME_START or not frames:
            frames.append(([], []))
        data, errs = frames[-1]
        if w & W_PARITY_ERR:
            errs.append((len(data), "parity"))
        if (w & (W_STOP1 | W_STOP2)) != (W_STOP1 | W_STOP2):
            errs.append((len(data), "framing"))
        data.append(w & 0xFF)
    return frames


def check_parity_bits(words):
    """Independent host check: the received parity bit (word bit 8) against
    the data, compared with the chip's parity-error flag."""
    return [((w >> 8) & 1) != even_parity(w & 0xFF) for w in words] == \
        [bool(w & W_PARITY_ERR) for w in words]


async def _receive(b, frames, clkdiv, period_bits, bad_parity=()):
    cpb = TICKS_PER_BIT * (clkdiv + 1)
    tx = b.ui(SbusTransmitter(frames, cpb, period_bits=period_bits, bad_parity=bad_parity),
              SBUS_PIN - 8)
    n = 25 * len(frames)
    cfg = EngineConfig(clkdiv=clkdiv, in_base=SBUS_PIN, jmp_pin=SBUS_PIN, in_right=True,
                       crc_in=True, crc_poly=0x8000, timeout=GAP_TICKS, y=1)
    await b.setup(0, program("sbus_rx"), 0, cfg)
    await b.dma(0, 0, n, rx=True)                 # every byte to the packet RAM
    await b.start(1)
    tx.go = True
    await b.run_until(lambda: tx.done, limit=200_000 * (clkdiv + 1))
    words = await b.ram_read(0, n)
    assert (await b.dma_state(0))[1] == 0, "not every byte arrived"
    return words


A = [0, 2047, 1024, 172, 1811, 992, 1, 2046, 1365, 682, 100, 1900, 512, 1536, 33, 2000]
B = [2047, 0, 1023, 1811, 172, 0, 2047, 7, 999, 1500, 250, 1750, 2047, 2047, 0, 1234]
C = [992] * 4 + [173, 1811] * 6


async def sbus(b, clkdiv=4):
    """Four frames at 10x real speed (7 ms frame period, scaled; with
    clkdiv=REAL_CLKDIV the same four frames at the real 100 kbaud):
    A: channels 0 and 2047 and many in between, no flags.
    B: other values (min/max on different channels), ch17 on, frame lost
       and failsafe set.
    A again, but byte 7 sent with a wrong parity bit: the chip flags exactly
       that byte and the host drops the frame.
    C: a normal frame after the error, received intact.
    Checks every byte, every flag and every channel, the chip's frame-start
    marks, and the chip's parity verdicts against the host's own."""
    frames = [pack_frame(A), pack_frame(B, FLAG_CH17 | FLAG_LOST | FLAG_FAILSAFE),
              pack_frame(A), pack_frame(C, FLAG_CH18)]
    words = await _receive(b, frames, clkdiv=clkdiv, period_bits=700, bad_parity={(2, 7)})
    assert check_parity_bits(words), [hex(w) for w in words]
    got = decode(words)
    assert [d for d, _ in got] == frames, [d for d, _ in got]
    assert [e for _, e in got] == [[], [], [(7, "parity")], []], got
    good = [unpack_frame(d) for d, e in got if not e]
    assert good == [(A, 0), (B, FLAG_CH17 | FLAG_LOST | FLAG_FAILSAFE), (C, FLAG_CH18)], good
    ch, flags = good[1]
    assert flags & FLAG_FAILSAFE and flags & FLAG_LOST and not flags & FLAG_CH18


async def sbus_realspeed(b):
    """One frame at the real 100 kbaud (CLKDIV = 49, 500 clocks per bit)."""
    frame = pack_frame(B, FLAG_FAILSAFE)
    words = await _receive(b, [frame], clkdiv=REAL_CLKDIV, period_bits=310)
    got = decode(words)
    assert got == [(frame, [])], got
    assert unpack_frame(got[0][0]) == (B, FLAG_FAILSAFE)


SCENARIOS = [sbus, sbus_realspeed]
