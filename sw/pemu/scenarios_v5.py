"""v5 scenarios (stage 2: the 32-bit CRC unit). Each runs on any bench.

10BASE-T with the Ethernet FCS generated and checked on chip: eth_tx_fcs
appends the FCS from the CRC register, eth_rx_fcs checks the CRC-32 residue
and reports good/bad per frame.
"""

from . import eth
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


def eth_tx_fcs_cfg(timeout=0xFFFF, nlp_div=11):
    """eth_tx_fcs: eth_tx's pins and link pulses; the CRC makes the FCS."""
    return EngineConfig(out_base=ETH_TD, set_base=ETH_TD, side_base=ETH_TD, out_count=1,
                        set_count=1, diff=True, out_right=True, autopull=True,
                        timeout=timeout, y=nlp_div, crc_out=True, crc32=True, crc_fcs=True,
                        crc_poly=POLY_V, crc_poly_x=POLY_H)


def eth_rx_fcs_cfg(rd_pin):
    return EngineConfig(in_base=rd_pin, jmp_pin=rd_pin, in_right=True, autopush=True,
                        timeout=4, y=RES_V, crc_in=True, crc32=True,
                        crc_poly=POLY_V, crc_poly_x=POLY_H)


async def eth_rx_fcs_setup(b, engine, rd_pin, addr, count):
    await b.setup(engine, program("eth_rx_fcs"), 0, eth_rx_fcs_cfg(rd_pin))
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
    mon = b.monitor(EthMonitor(ETH_TD, ETH_TD + 1))
    await b.setup(0, program("eth_tx_fcs"), 0, eth_tx_fcs_cfg(timeout=400, nlp_div=2))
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
    assert len(quiet) >= 2 and {t1 - t0 for t0, t1 in quiet} == {3 * 402 + 8}, mon.nlps


async def _rx_fcs(b, frames, expect, gap_ns=120_000, **line):
    src = EthSource(frames, gap_ns=gap_ns, **line)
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
    await b.setup(0, program("eth_tx_fcs"), 0, eth_tx_fcs_cfg(timeout=300, nlp_div=1))
    await eth_rx_fcs_setup(b, 1, ETH_TD, 512, 400)
    await b.start(3, loopback=True)
    await eth_send_fcs(b, frame)
    await eth_wait_frame(b)
    end = await dma_addr(b, 1)
    data, nbits, ok = eth.rx_fcs_decode(await b.ram_read(512, end - 512))
    assert data == eth.with_fcs(frame) and ok, data.hex()


V5_SCENARIOS = [eth_tx_fcs, eth_rx_fcs, eth_rx_fcs_full, eth_loopback_fcs]
