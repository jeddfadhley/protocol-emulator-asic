"""The real-signal round's recordings, as the tooling sees them.

Only what the lab declared before any recording was made (lab.py's REC_*
specs: device, lines, sample rates) plus each protocol's fixed parameters.
Nothing here comes from a recording's content. The numbers marked "rule"
are fixed by the round's pre-registration, not by this file; this file
holds the values the draft proposes, and the pre-registration's commit
pins them.

Pins: line k of `rx_lines` goes to the chip input PIN_BITS[k], which on the
Basys 3 is Pmod JC(k+1): ui_in[1] (JC1), ui_in[2] (JC2), ui_in[3] (JC3),
ui_in[7] (JC4). The same pins on the model and the FPGA. ui_in[0] is not
used (on the Basys 3 it is the differential XADC input), ui_in[4..6] are
the host's SPI port.
"""

CHIP_CLOCK = 50_000_000
PIN_BITS = (17, 18, 19, 23)                 # trace/stimulus bits of ui_in[1], [2], [3], [7]
PIN_NAMES = ("ui_in[1] (JC1)", "ui_in[2] (JC2)", "ui_in[3] (JC3)", "ui_in[7] (JC4)")
PHASES = (0, 1, 2, 3)                       # rule: replay phases, in quarters of a sample period

DEVICES = {
    # lines: what the lab wired to XIAO D6, D7, D8 (sigrok D2, D3, D4), in order.
    # rx_lines: the lines the receiver gets, in pin order (JC1, JC2, ...).
    # gap_ms (rule): an idle stretch of the receiver's lines longer than this is
    #   shortened to it; at least twice the protocol's longest constant stretch
    #   inside a frame or between frames that a receiver may need to time.
    "can-bluepill": dict(
        day="2026-12-14", protocol="can", rates=(5_000_000, 2_000_000),
        lines=("bus", "sender_tx", "chronium_tx"), rx_lines=(0,), gap_ms=1.0,
        params=dict(bitrate=500_000),
        why_gap="CAN: longest legal constant run in a frame is 5 bits (stuffing), "
                "11 recessive bits end a frame; 1 ms is 500 bit times"),
    "ps2-usb-keyboard": dict(
        day="2026-12-14", protocol="ps2", rates=(1_000_000, 500_000),
        lines=("clk", "data"), rx_lines=(0, 1), gap_ms=10.0, params={},
        why_gap="PS/2: a frame is about 1 ms (clock 10-16.7 kHz); nothing a device-to-host "
                "receiver times is longer than 2 ms"),
    "spi-pico-master": dict(
        day="2026-12-14", protocol="spi", rates=(5_000_000,),
        lines=("sck", "mosi", "cs"), rx_lines=(0, 1, 2), gap_ms=1.0,
        params=dict(sck_hz=1_000_000, cpol=0, cpha=0, bitorder="msb-first", wordsize=8),
        why_gap="SPI: clocked by SCK; nothing to time between bytes"),
    "onewire-ds18b20": dict(
        day="2026-12-17", protocol="onewire", rates=(1_000_000, 500_000),
        lines=("dq",), rx_lines=(0,), gap_ms=5.0, params={},
        why_gap="1-Wire: the longest timed interval is the reset pulse, at most 960 us"),
    "can-teensy": dict(
        day="2026-12-17", protocol="can", rates=(5_000_000, 2_000_000),
        lines=("bus", "sender_tx", "chronium_tx"), rx_lines=(0,), gap_ms=1.0,
        params=dict(bitrate=500_000),
        why_gap="as can-bluepill"),
    "ir-nec-remote": dict(
        day="2026-12-17", protocol="nec", rates=(1_000_000, 500_000),
        lines=("out",), rx_lines=(0,), gap_ms=120.0, params={},
        why_gap="NEC: repeat codes come every 108 ms (idle up to about 97 ms between them); "
                "120 ms keeps every NEC timing, the repeat period included"),
    # test only: the receive round's example hand-in receives UART; never a recording
    "uart-synthetic": dict(
        day=None, protocol="uart", rates=(1_000_000,), lines=("rx",), rx_lines=(0,),
        gap_ms=2.0, params=dict(baud=115200), why_gap="test device"),
}

ROUND_DEVICES = [k for k, d in DEVICES.items() if d["day"]]


def gap_samples(device, rate):
    return int(round(DEVICES[device]["gap_ms"] * 1e-3 * rate))


def pin_mask(device):
    m = 0
    for k in range(len(DEVICES[device]["rx_lines"])):
        m |= 1 << PIN_BITS[k]
    return m


def payload_bits(device, msg):
    """The host-rule size of one message (receive round's W formula)."""
    p = DEVICES[device]["protocol"]
    if p == "can":
        return 29 + 4 + 8 * len(msg["data"]) if msg["ext"] else 11 + 4 + 8 * len(msg["data"])
    if p == "nec":
        return 1 if msg.get("repeat") else 16 + (8 if msg["address"] > 0xFF else 0)
    if p == "onewire":
        return 2 if "reset" in msg else 8
    return 8                                  # ps2, spi, uart: one byte
