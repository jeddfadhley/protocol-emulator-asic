"""Ethernet trigger: a reply on the wire at a fixed time, with no host.

Engine 1 runs `eth_trigger`, eth_rx's receiver with the CRC unit hashing
the first 112 bits of every frame (both MAC addresses and the EtherType).
When the signature matches Y, it waits the 9.6 us interframe gap after the
frame ends and raises flag 0. At 60 MHz it reserves engine 0 with flag 7
before the gap. Engine 0 finishes any NLP and preloads the staged count.

The test times the reply's first bit against the sender's scheduled end
of TP_IDL. An aligned sender gives 485 clocks at 50 MHz or 578 at 60 MHz,
with engine 0 pre-armed. The asynchronous input adds up to one
clock of sampling uncertainty.
"""

from .. import eth
from ..periph import EthMonitor, EthSource
from ..host import EngineConfig


POLY = 0x1021          # CRC-16/CCITT, left-justified (16 bits)
HEADER_BITS = 112      # destination MAC, source MAC, EtherType
ETHERTYPE = 0x88B5     # IEEE "local experimental"

ETH_TD = 0             # uio[0] = TD+, uio[1] = TD- (as in scenarios.py)
ETH_RD = 8             # ui_in[0]: the receive pair, after a comparator

ME = b"\x02PEMU\x01"
LAPTOP = b"\xaa\xbb\xcc\x00\x00\x01"


def signature(frame, nbits=HEADER_BITS):
    """The CRC unit's value after the first nbits of a frame, as received
    (LSB first): crc = (crc << 1) ^ (poly if crc[15] ^ bit)."""
    crc = 0
    for bit in eth.bits_lsb_first(frame)[:nbits]:
        fb = (crc >> 15) ^ bit
        crc = ((crc << 1) & 0xFFFF) ^ (POLY if fb else 0)
    return crc


def trigger_frame(payload, src=LAPTOP):
    return eth.ethernet(ME, src, ETHERTYPE, payload.ljust(46, b"\0"))


def reply_frame(n):
    return eth.ethernet(LAPTOP, ME, ETHERTYPE, (b"PEMU fired #%d" % n).ljust(46, b"\0"))


def trigger_cfg(sig):
    return EngineConfig(in_base=ETH_RD, jmp_pin=ETH_RD, crc_in=True, crc_poly=POLY,
                        crc_init=0, timeout=4, y=sig)


async def arm(b, frame):
    """Stage a reply: RAM image and engine 0's DMA. Nothing is sent yet."""
    img = eth.tx_image(eth.with_fcs(frame))
    await b.ram_write(0, img)
    await b.dma(0, 0, len(img))


async def _run(b, frames, phase_ns=0.0, ppm=0.0, tx_timeout=4000, nlp_div=1, align_to_pulse=False):
    """Send `frames` to the chip; re-arm a reply after each one it answers.
    Returns (monitor, source)."""
    from ..scenarios import eth_tx_cfg, program    # (scenarios imports this module)
    mon = b.monitor(EthMonitor(ETH_TD, ETH_TD + 1, b.core_hz))
    await b.setup(0, program("eth_tx_trigger", b.core_hz), 0, eth_tx_cfg(timeout=tx_timeout, nlp_div=nlp_div))
    await b.setup(1, program("eth_trigger", b.core_hz), 0, trigger_cfg(signature(trigger_frame(b""))))
    await b.push(1, HEADER_BITS - 1)
    await arm(b, reply_frame(0))
    await b.start(3)
    wire = [eth.with_fcs(f) for f in frames]
    start_ns = 40_000
    if align_to_pulse:
        # Anchor to an observed pulse so SPI setup time cannot move the test
        # out of the collision window. Put the fire flag inside the next NLP.
        await b.run_until(lambda: mon.nlps, 20_000)
        next_pulse = mon.nlps[-1] + (nlp_div + 1) * (tx_timeout + 2) + 9
        frame_clocks = 48 * (8 + len(wire[0])) + 18
        start_clocks = next_pulse + 3 - 572 - frame_clocks - (b.cycles - 1)
        assert start_clocks > 0
        start_ns = round(start_clocks / 3) * 50  # three clocks, integer ns
    src = b.ui(EthSource(wire, core_hz=b.core_hz, gap_ns=400_000,
                         start_ns=start_ns, phase_ns=phase_ns, ppm=ppm), ETH_RD - 8)
    src.t0 = b.cycles          # the first step advances one core clock
    answered = 0
    while not src.done or len(mon.frames) > answered:
        await b.run_until(lambda: len(mon.frames) > answered or src.done, 2_000_000)
        if len(mon.frames) > answered:
            answered += 1
            await arm(b, reply_frame(answered))
    await b.run(30_000)
    assert not mon.errors, mon.errors
    return mon, src


def latencies(mon, src, which):
    """Clocks from the source's scheduled end of TP_IDL to the first TX bit."""
    ends = [src.t0 - 1 + src.frame_ends[i] * src.core_hz / 1e9 for i in which]
    return [t - e for t, e in zip(mon.frame_times, ends)]


async def eth_trigger(b):
    """Five frames arrive: a matching one, one from another sender, one with
    another EtherType, then two matching ones (long and short). Exactly the
    three matching frames are answered, each with the reply staged for it,
    and every reply leaves the same number of clocks after its trigger
    ends (within the receiver's one-clock sampling)."""
    frames = [trigger_frame(b"go"),
              trigger_frame(b"go", src=b"\xaa\xbb\xcc\x00\x00\x02"),
              eth.ethernet(ME, LAPTOP, 0x0800, bytes(46)),
              trigger_frame(bytes(range(200))),
              trigger_frame(b"")]
    mon, src = await _run(b, frames)
    assert mon.frames == [eth.with_fcs(reply_frame(n)) for n in range(3)], len(mon.frames)
    lat = latencies(mon, src, [0, 3, 4])
    expected = {50_000_000: 485, 60_000_000: 578}[b.core_hz]
    print(f"{b.core_hz} Hz aligned trigger latency (clocks): {lat}")
    assert lat == [expected] * 3, lat


async def eth_trigger_phase(b):
    """With a 100 ppm longer bit period and a different phase, the latency is
    the same as with an ideal sender, to within one clock."""
    frames = [trigger_frame(b"one"), trigger_frame(bytes(100))]
    mon, src = await _run(b, frames, phase_ns=13.0, ppm=100.0)
    assert len(mon.frames) == 2, len(mon.frames)
    lat = latencies(mon, src, [0, 1])
    print(f"{b.core_hz} Hz, +100 ppm period, 13 ns phase (clocks): {lat}")
    assert max(lat) - min(lat) <= 1, lat
    nominal = {50_000_000: 485, 60_000_000: 578}[b.core_hz]
    assert all(abs(t - nominal) <= 1 for t in lat), lat
    expected = ((485.0605, 484.5550) if b.core_hz == 50_000_000 else (578.8726, 578.2660))
    assert all(abs(t - ref) < 0.0001 for t, ref in zip(lat, expected, strict=True)), lat


async def eth_trigger_pulse_overlap(b):
    """An ordinary TX would enter its pulse handler as the timed flag arrives."""
    mon, src = await _run(b, [trigger_frame(b"go")], align_to_pulse=True,
                          tx_timeout=4200, nlp_div=0)
    assert mon.frames == [eth.with_fcs(reply_frame(0))]
    assert latencies(mon, src, [0]) == [578.0]


SCENARIOS = [eth_trigger, eth_trigger_phase]
