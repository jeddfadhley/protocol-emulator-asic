"""v5 scenarios (stage 2: the 32-bit CRC unit). Each runs on any bench.

10BASE-T with the Ethernet FCS generated and checked on chip: eth_tx_fcs
appends the FCS from the CRC register, eth_rx_fcs checks the CRC-32 residue
and reports good/bad per frame.
"""

from . import eth, ethfirmware
from .host import EngineConfig
from .model import A_DMA0_ADDR, A_DMA0_COUNT
from .periph import EthMonitor, EthSource
from .scenarios import ETH_RD, ETH_TD, eth_wait_frame, program

POLY_V, POLY_H = eth.CRC32_POLY >> 16, eth.CRC32_POLY & 0xFFFF
RES_V, RES_H = eth.RESIDUE >> 16, eth.RESIDUE & 0xFFFF


async def dma_wide(b, channel, addr, count, rx=False):
    """v5 1b: a channel over the whole RAM (DMAn_ADDR, DMAn_COUNT)."""
    await b.write(A_DMA0_ADDR + 2 * channel, addr | int(rx) << 15)
    await b.write(A_DMA0_COUNT + 2 * channel, count)


async def dma_addr(b, channel):
    return (await b.read(A_DMA0_ADDR + 2 * channel, pop=False)) & 1023


def eth_tx_fcs_cfg(timeout=0xFFFF, nlp_div=None, core_hz=50_000_000):
    """eth_tx_fcs: eth_tx's pins and link pulses; the CRC makes the FCS."""
    if nlp_div is None:
        nlp_div = ethfirmware.nlp_divider(core_hz)
    return EngineConfig(out_base=ETH_TD, set_base=ETH_TD, side_base=ETH_TD, out_count=1,
                        set_count=1, diff=True, out_right=True, autopull=True,
                        timeout=timeout, y=nlp_div, crc_out=True, crc32=True, crc_fcs=True,
                        crc_poly=POLY_V, crc_poly_x=POLY_H)


def eth_rx_fcs_cfg(rd_pin):
    return EngineConfig(in_base=rd_pin, jmp_pin=rd_pin, in_right=True, autopush=True,
                        timeout=4, y=RES_V, crc_in=True, crc32=True,
                        crc_poly=POLY_V, crc_poly_x=POLY_H)


async def eth_rx_fcs_setup(b, engine, rd_pin, addr, count):
    await b.setup(engine, program("eth_rx_fcs", b.core_hz), 0, eth_rx_fcs_cfg(rd_pin))
    await b.push(engine, RES_H)  # the residue's low half, pulled once into OSR
    await dma_wide(b, engine, addr, count, rx=True)


async def eth_send_fcs(b, frame, origin=0, channel=0):
    img = eth.tx_fcs_image(frame)
    await b.ram_write(origin, img)
    await dma_wide(b, channel, origin, len(img))
    await b.flag_set(1)
    return img


async def eth_tx_fcs(b):
    """The link partner sees correct frames whose FCS the chip computed, and
    the same exact bit timing and link pulses as eth_tx."""
    mon = b.monitor(EthMonitor(ETH_TD, ETH_TD + 1, b.core_hz))
    await b.setup(0, program("eth_tx_fcs", b.core_hz), 0, eth_tx_fcs_cfg(timeout=400, nlp_div=2))
    await b.start(1)
    await b.run_until(lambda: len(mon.nlps) >= 2, 20_000)
    frames = [eth.udp_frame(b"FCS made on chip"), eth.udp_frame(bytes(range(100))), b"\x01" * 20]
    for f in frames:
        await eth_send_fcs(b, f)
        n = len(mon.frames)
        await b.run_until(lambda: len(mon.frames) > n or mon.errors, 60_000)
    await b.run_until(lambda: len(mon.nlps) >= 4, 20_000)
    assert not mon.errors, mon.errors
    assert mon.frames == [eth.with_fcs(f) for f in frames]
    quiet = [(t0, t1) for t0, t1 in zip(mon.nlps, mon.nlps[1:])
             if not any(t0 < f < t1 for f in mon.frame_times)]
    period = 3 * 402 + 3 + b.core_hz // 10_000_000
    assert len(quiet) >= 2 and {t1 - t0 for t0, t1 in quiet} == {period}, mon.nlps


async def _rx_fcs(b, frames, expect, gap_ns=120_000, **line):
    src = EthSource(frames, core_hz=b.core_hz, gap_ns=gap_ns, **line)
    await eth_rx_fcs_setup(b, 1, ETH_RD, 0, 0x7FF)
    await b.start(2)
    b.ui(src, ETH_RD - 8)
    ends = []
    for _ in frames:
        await eth_wait_frame(b, limit=400_000)
        ends.append(await dma_addr(b, 1))
    words = await b.ram_read(0, ends[-1])
    start = 0
    for f, good, end in zip(frames, expect, ends):
        data, nbits, ok = eth.rx_fcs_decode(words[start:end])
        assert data == f, (data.hex(), f.hex())
        assert ok == good, (ok, good, f.hex())
        start = end


async def eth_rx_fcs(b):
    """Good frames pass the on-chip FCS check; one flipped bit anywhere
    (data or FCS) fails it."""
    good = [eth.with_fcs(eth.udp_frame(b"checked on chip")), eth.with_fcs(b"\x02" * 46)]
    bad = bytearray(good[0])
    bad[20] ^= 0x10
    bad_fcs = bytearray(good[1])
    bad_fcs[-1] ^= 0x80
    await _rx_fcs(b, [good[0], bytes(bad), good[1], bytes(bad_fcs)], [True, False, True, False],
                  phase_ns=7.0, ppm=100.0, jitter_ns=2.0)


async def eth_rx_fcs_full(b):
    """A maximum-size frame (1,514 bytes + FCS, 763 words) into the 1,024-word
    RAM, its FCS checked on chip."""
    f = eth.with_fcs(eth.udp_frame(bytes((7 * i) & 255 for i in range(1472))))
    assert len(f) == 1518
    await _rx_fcs(b, [f], [True])


async def eth_loopback_fcs(b):
    """eth_tx_fcs to eth_rx_fcs on chip: no FCS computed on the host."""
    frame = eth.udp_frame(b"FCS made and checked on chip")
    await b.setup(0, program("eth_tx_fcs", b.core_hz), 0, eth_tx_fcs_cfg(timeout=300, nlp_div=1))
    await eth_rx_fcs_setup(b, 1, ETH_TD, 512, 400)
    await b.start(3, loopback=True)
    await eth_send_fcs(b, frame)
    await eth_wait_frame(b)
    end = await dma_addr(b, 1)
    data, nbits, ok = eth.rx_fcs_decode(await b.ram_read(512, end - 512))
    assert data == eth.with_fcs(frame) and ok, data.hex()


async def eth_queued_pair(b, fcs):
    """Keep the next TX request pending across TP_IDL and measure the idle gap."""
    from .scenarios import eth_tx_cfg
    mon = b.monitor(EthMonitor(ETH_TD, ETH_TD + 1, b.core_hz))
    frames = [eth.udp_frame(bytes([i])) for i in (1, 2)]
    wire = [eth.with_fcs(f) for f in frames]
    if fcs:
        name, cfg = "eth_tx_fcs", eth_tx_fcs_cfg(core_hz=b.core_hz)
        words = eth.tx_fcs_image(frames[0]) + eth.tx_fcs_image(frames[1])
    else:
        name, cfg = "eth_tx", eth_tx_cfg(core_hz=b.core_hz)
        words = eth.tx_image(wire[0]) + eth.tx_image(wire[1])
    await b.setup(0, program(name, b.core_hz), 0, cfg)
    await b.ram_write(0, words)
    await dma_wide(b, 0, 0, len(words))
    await b.start(1)
    await b.flag_set(1)
    await b.run_until(lambda: mon.cur != 0, 500)
    await b.flag_set(1)
    await b.run_until(lambda: len(mon.frames) == 2 or mon.errors, 20_000)
    assert not mon.errors and mon.frames == wire, mon.errors
    for start, release, frame in zip(mon.frame_times, mon.frame_releases, wire, strict=True):
        assert release - start == (8 + len(frame)) * 8 * 6 + 18
    # Release, 576 guard clocks, restore divider + jump, WAIT and TX setup.
    assert mon.frame_times[1] - mon.frame_releases[0] == (589 if fcs else 583), mon.frame_times


V5_SCENARIOS = [eth_tx_fcs, eth_rx_fcs, eth_rx_fcs_full, eth_loopback_fcs]


# ----- stage 5: receive line decoding and clock recovery (pe_line) -----
# Each engine's pe_line replaces its view of pins 12-14 with RX_BIT, RX_CLK
# and RX_EVT (LINECFG.EN). Registers: extension offsets 0-3.

from .host import ext_writes  # noqa: E402
from .model import A_PIN_OE, A_PIN_SET  # noqa: E402
from .periph_line import UsbFsSource  # noqa: E402
from . import can, usb  # noqa: E402

CODE_NRZ, CODE_NRZI, CODE_MAN, CODE_BIPH = range(4)
RX_BIT, RX_CLK, RX_EVT = 12, 13, 14


def linecfg(rx_pin, code, inv=False, stuff=0, ones=False, se0=False, sync_fall=False):
    return ((rx_pin & 15) | 1 << 4 | code << 5 | int(inv) << 7 | (stuff & 7) << 8
            | int(ones) << 11 | int(se0) << 12 | int(sync_fall) << 13)


async def line_setup(b, engine, cfg, bitinc, sample):
    """BITINC, LINEPH, then LINECFG: without EN first, so the decoder has
    seen the line's level before it starts."""
    await b.apply(ext_writes(engine, {1: bitinc, 2: sample, 0: cfg & ~0x10})
                  + ext_writes(engine, {0: cfg}))


async def line_stat(b, engine):
    await b.write(0x78, 2)
    v = await b.read(0x40 + 16 * engine + 3, pop=False)
    await b.write(0x78, 0)
    return v


# USB full speed at 50 MHz: 12/50 x 65536 = 15728.6
USB_FS_BITINC = 15729
USB_FS_DP = 9            # ui_in[1] = D+, ui_in[2] = D- (RX_PIN + 1)
USB_CRC16_RESIDUE = 0x800D


def usb_fs_rx_cfg():
    return EngineConfig(in_base=RX_BIT, jmp_pin=RX_EVT, in_right=True, out_right=True,
                        autopush=True, push_thresh=8, crc_in=True, crc_poly=0x8005,
                        y=USB_CRC16_RESIDUE)


async def _usb_fs(b, packets, **line):
    src = UsbFsSource(packets, **line)
    await b.setup(0, program("usb_fs_rx"), 0, usb_fs_rx_cfg())
    await line_setup(b, 0, linecfg(USB_FS_DP, CODE_NRZI, stuff=6, ones=True, se0=True),
                     USB_FS_BITINC, 0x80)
    await dma_wide(b, 0, 0, 0x7FF, rx=True)
    await b.start(1)
    b.ui(src.dp, USB_FS_DP - 8)
    b.ui(src.dm, USB_FS_DP - 7)
    await b.run_until(lambda: src.done, limit=200_000)
    await b.run(200)
    words = await b.ram_read(0, await dma_addr(b, 0))
    return usb_fs_split(words)


def usb_fs_split(words):
    """usb_fs_rx's words -> [(packet bytes, CRC-16 good)]: bytes are in bits
    15:8 of words whose bits 7:0 are 0; a status word ends each packet."""
    got, cur = [], []
    for w in words:
        if w & 0xFF:
            got.append((bytes(cur), w == 0xFFFF))
            cur = []
        else:
            cur.append(w >> 8)
    return got


async def usb_fs_rx(b):
    """USB full-speed packets (12 Mbit/s, 4.17 clocks per bit) received with
    pe_line doing NRZI, unstuffing and SE0: tokens, a handshake, and DATA
    packets whose CRC-16 the chip checks (one corrupted). The sender's clock
    is 0.25% fast (the spec allows 0.25%) and every edge moves by up to 4 ns.
    Untested on hardware."""
    data = [usb.data_packet(usb.PID_DATA0, b"\x80\x06\x00\x01\x00\x00\x40\x00"),
            usb.data_packet(usb.PID_DATA1, bytes([0xFF] * 20 + list(range(40)))),
            usb.data_packet(usb.PID_DATA0, b"")]
    bad = bytearray(data[1])
    bad[5] ^= 0x04
    packets = [usb.token(usb.PID_SETUP, 0, 0), data[0], usb.handshake(usb.PID_ACK),
               data[1], bytes(bad), usb.token(usb.PID_IN, 5, 1), data[2]]
    got = await _usb_fs(b, packets, ppm=2500.0, phase_ns=7.0, jitter_ns=4.0)
    assert [p for p, _ in got] == packets, [p.hex() for p, _ in got]
    assert [ok for _, ok in got][1::2] == [True, True, False]


async def usb_fs_rx_slow(b):
    """The same with the sender 0.25% slow and a different phase."""
    packets = [usb.data_packet(usb.PID_DATA1, bytes(range(64))), usb.handshake(usb.PID_NAK)]
    got = await _usb_fs(b, packets, ppm=-2500.0, phase_ns=13.0, jitter_ns=4.0, seed=3)
    assert got == [(packets[0], True), (packets[1], False)], got


# 10BASE-T with the recovered line clock

def eth_rx_line_cfg(rd_pin):
    return EngineConfig(in_base=RX_BIT, jmp_pin=RX_EVT, in_right=True, autopush=True,
                        timeout=0, y=RES_V, crc_in=True, crc32=True,
                        crc_poly=POLY_V, crc_poly_x=POLY_H)


def eth_line_decode(words):
    """eth_rx_line's words for one frame -> (bytes with FCS, FCS good)."""
    status = words[-1]
    data = bytearray()
    for w in words[:-1]:
        data += bytes((w & 0xFF, w >> 8))
    if status >> 8 == 0:   # odd: the last word's high byte is fill
        data = data[:-1]
    return bytes(data), not status & 1


async def eth_rx_line(b, ppm=100, phase_ns=9):
    """10BASE-T receive with pe_line doing Manchester decoding and clock
    recovery: 3 instructions per bit, the FCS checked on chip, with
    clock error, phase offset and jitter; one bad frame. Untested on hardware."""
    good = [eth.with_fcs(eth.udp_frame(b"line helper")), eth.with_fcs(eth.udp_frame(bytes(range(99))))]
    bad = bytearray(good[0])
    bad[30] ^= 1
    frames = [good[0], bytes(bad), good[1]]
    src = EthSource(frames, core_hz=b.core_hz, gap_ns=120_000, phase_ns=phase_ns, ppm=ppm, jitter_ns=3.0, link_pulses=True)
    await b.setup(1, program("eth_rx_line", b.core_hz), 0, eth_rx_line_cfg(ETH_RD))
    await line_setup(b, 1, linecfg(ETH_RD, CODE_MAN), ethfirmware.bitinc(b.core_hz), 0xC0)
    await b.push(1, RES_H)
    await dma_wide(b, 1, 0, 0x7FF, rx=True)
    await b.start(2)
    b.ui(src, ETH_RD - 8)
    ends = []
    for _ in frames:
        await eth_wait_frame(b, limit=400_000)
        ends.append(await dma_addr(b, 1))
    words = await b.ram_read(0, ends[-1])
    start = 0
    for f, end, want in zip(frames, ends, [True, False, True]):
        data, ok = eth_line_decode(words[start:end])
        assert data == f and ok == want, (data.hex(), f.hex(), ok)
        start = end


# CAN 1 Mbit/s at 50 MHz: 50 clocks per bit, 65536 / 50 = 1310.7
CAN_BITINC = 1311
CAN_RXD, CAN_TXD = 11, 12   # ui_in[3]; uo_out[4] (pin 12 is an output: the engine's input view is replaced)


def can_rx_line_cfg():
    return EngineConfig(set_base=CAN_TXD, set_count=1, in_base=RX_BIT, jmp_pin=RX_EVT,
                        autopush=True, crc_in=True, crc_poly=can.CRC15_POLY << 1)


async def _can_line_start(b, tx):
    from .periph_ext import CanBus
    await b.write(A_PIN_SET, 1 << CAN_TXD)
    await b.write(A_PIN_OE, 1 << CAN_TXD)
    await b.setup(0, program("can_rx_line"), 0, can_rx_line_cfg())
    await line_setup(b, 0, linecfg(CAN_RXD, CODE_NRZ, stuff=5, sync_fall=True), CAN_BITINC, 0xC0)
    await dma_wide(b, 0, 0, 0x7FF, rx=True)
    await b.start(1)
    tx.idle_bits = 0
    b.ui(CanBus(CAN_TXD, [tx]), CAN_RXD - 8)


async def can_rx_line_bad_crc(b):
    """A frame with a wrong CRC is reported (0xFFFE) and not acknowledged;
    the next one is received and acknowledged."""
    from .periph_ext import CanNode
    frames = [(0x2A5, b"\x01\x02", False, True), (0x2A5, b"\x01\x02")]
    tx = CanNode(50, tx_queue=frames, ack=False, name="tx")
    await _can_line_start(b, tx)
    await b.run_until(lambda: tx.errors, limit=200 * 50)
    tx.queue.pop(0)
    await b.run_until(lambda: not tx.queue and tx.phase is None, limit=400 * 50)
    await b.run(4 * 50)
    assert tx.acked == [False, True], tx.acked
    got = can_line_split(await b.ram_read(0, await dma_addr(b, 0)))
    assert [st for *_, st in got] == [0xFFFE, 0xFFFF], got
    assert got[1][:2] == (0x2A5, b"\x01\x02"), got


async def can_rx_line(b):
    """CAN receive + ACK with pe_line doing bit timing, hard sync and
    destuffing: the sender sees every frame acknowledged, the host gets the
    fields. Untested on hardware."""
    from .periph_ext import CanNode
    frames = [(0x123, b"PEMU"), (0x000, b"\x00\x00\xff\xff\x00"), (0x7FF, b""),
              (0x555, bytes(range(8))), (0x3E0, b"\xff" * 8)]
    tx = CanNode(50, tx_queue=frames, ack=False, name="tx")
    await _can_line_start(b, tx)
    await b.run_until(lambda: not tx.queue and tx.phase is None, limit=len(frames) * 200 * 50)
    await b.run(4 * 50)
    assert not tx.errors, tx.errors
    assert tx.acked == [True] * len(frames), tx.acked
    words = await b.ram_read(0, await dma_addr(b, 0))
    got = can_line_split(words)
    assert [st for *_, st in got] == [0xFFFF] * len(frames), got
    assert [(i, d) for i, d, _ in got] == frames, got


def can_line_split(words):
    """can_rx_line's words -> [(ident, data, status)]."""
    out, k = [], 0
    while k + 2 < len(words):
        ident, dlc = words[k] >> 3, min(words[k + 1], 8)
        nbits = 8 * dlc + 15
        full = nbits // 16
        body = words[k + 2:k + 2 + full]
        rest = words[k + 2 + full]
        bits = [(w >> (15 - j)) & 1 for w in body for j in range(16)]
        r = nbits - 16 * full
        bits += [(rest >> (r - 1 - j)) & 1 for j in range(r)]
        data = bytes(int("".join(map(str, bits[8 * i:8 * i + 8])), 2) for i in range(dlc))
        out.append((ident, data, words[k + 3 + full]))
        k += 4 + full
    return out


V5_SCENARIOS += [usb_fs_rx, usb_fs_rx_slow, eth_rx_line, can_rx_line, can_rx_line_bad_crc]


async def profile_scenario(b, case):
    if case == "trigger_pulse":
        from .more.ethtrigger import eth_trigger_pulse_overlap
        await eth_trigger_pulse_overlap(b)
    elif case == "queued":
        await eth_queued_pair(b, False)
    elif case == "queued_fcs":
        await eth_queued_pair(b, True)
    else:
        ppm, phase = case
        await eth_rx_line(b, ppm=ppm, phase_ns=phase)


ETH_PROFILE_CASES = [(60_000_000, "trigger_pulse"), (60_000_000, "queued"), (60_000_000, "queued_fcs")] + [
    (hz, (ppm, phase)) for hz in (60_000_000, 66_000_000)
    for ppm, phase in ((-100, 1), (-100, 12), (100, 4), (100, 15))
]
