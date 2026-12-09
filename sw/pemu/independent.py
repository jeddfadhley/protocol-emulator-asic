"""Independent protocol checks: does PEMU really speak each protocol?

Our scenarios (scenarios.py, scenarios_ext.py, more/*.py) check the chip
with device models that we wrote. Here a second opinion comes from code we
did not write: sigrok's protocol decoders (sigrok.py runs them unmodified).
Each check

  1. runs an existing scenario, unchanged, with a pin recorder attached;
  2. decodes the relevant pins with the sigrok decoder (stacked where the
     protocol sits on another one, e.g. DMX512 on UART);
  3. asserts that what sigrok decoded equals what the scenario sent or
     received, and that sigrok raised no warnings or errors, except the
     ones a scenario provokes on purpose (each is named and expected).

Timing: the model runs one sample per clock at 50 MHz, and the trace is
always handed to sigrok as 50 MHz samples. Where a decoder takes a baud
rate we pass the scenario's own. Eight decoders have real-world timing
built in (1-Wire, NEC, WS2812, DALI, DHT22, DMX512, Wiegand, S.BUS): their
checks run the scenario at the real protocol speed (the CLKDIV a real
50 MHz chip would use), so sigrok sees true 50 MHz samples of real-speed
signals. Five of those (1-Wire, NEC, DALI, Wiegand, S.BUS) take 10 s to
several minutes at real speed, so CHECKS runs them in a fast variant (the
scenario 10-880x faster than real, decoded with a "fake" sample rate that
makes the scaled time look real) and REAL_TIMING holds their real-speed
variants (run by `--timing real` and by the sigrok workflow on every CI
test run). WS2812, DHT22 and DMX512 are cheap at real speed and run only
that way.

Some ui_in pins read 0 until their device is attached (the bench drives
ui_in from devices only). Where that would look like a bus event, the
trace is cut to start where the line first sits at its idle level.

    cd sw && python3 -m pemu.independent                # the 28 checks (CHECKS)
    cd sw && python3 -m pemu.independent --timing real  # the 6 real-speed variants
    cd sw && python3 -m pemu.independent --timing all   # both
    cd sw && python3 -m pemu.independent --timing stacked  # the 12 stacked device decoders

The stacked device decoders (pemu.stacked: an SPI flash, an SD card, an
I2C RTC, Modbus RTU, an STM32 JTAG chain, a 1-Wire thermometer, ...) are a
separate set with their own count ("stacked decoders: N/12"). They read
device transactions sent through the same shipped programs; they are not
protocols and are never added to the protocol count above.
"""

import argparse
import asyncio
import functools
import re
import sys
import time

from . import scenarios as sc
from . import scenarios_ext as ext
from . import sigrok
from .bench import ModelBench
from .more import dali as m_dali
from .more import i2s as m_i2s
from .more import jtag as m_jtag
from .more import lin as m_lin
from .more import mdio as m_mdio
from .more import sbus as m_sbus
from .more import wiegand as m_wiegand
from .music import MIDI_PIN

CLOCK = 50e6
U = sigrok.Trace.ui          # trace bit of ui_in[k]

# Annotation classes that mean "something is wrong" in the decoders used here.
PROBLEMS = {
    "rx-warning", "tx-warning", "rx-parity-err", "tx-parity-err",   # uart
    "warning", "warnings", "error", "inline_error",                # i2c, spi, can, ir_nec, onewire_link, lin, dmx512, i2s, sbus, usb_signalling
    "frame-error",                                                 # mdio
    "sync-err", "crc5-err", "crc16-err", "packet-invalid",         # usb_packet
    "parity-err",                                                  # ps2
    "text-error",                                                  # midi
}


# ----- helpers -----

def record(scenario, after=0):
    """Run `scenario` on a fresh model bench with a Trace attached first.
    `after`: clocks to keep recording once the scenario has returned (the
    chip keeps running; e.g. a STOP or a latch gap that follows the last
    host access)."""
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    asyncio.run(scenario(b))
    if after:
        asyncio.run(b.run(after))
    return tr.samples


def from_idle(samples, bit, level=1):
    """The trace from the first sample where `bit` is at its idle level
    (cuts off the time before a ui_in device was attached)."""
    for i, v in enumerate(samples):
        if (v >> bit) & 1 == level:
            return samples[i:]
    raise AssertionError(f"trace bit {bit} never at {level}")


def anns(results, names, decoder=None):
    """(ss, es, name, first text) of the annotations named in `names`."""
    if isinstance(names, str):
        names = {names}
    return [(ss, es, d[0], d[1][0]) for ss, es, name, kind, d in results
            if kind == "ann" and d[0] in names and (decoder is None or name == decoder)]


def problems(results, allowed=lambda ss, es, name, text: False):
    """Warning/error annotations that `allowed` does not explain."""
    return [(ss, dec, d[0], d[1][0]) for ss, es, dec, kind, d in results
            if kind == "ann" and d[0] in PROBLEMS and not allowed(ss, es, d[0], d[1][0])]


def no_problems(results, allowed=lambda ss, es, name, text: False):
    bad = problems(results, allowed)
    assert not bad, f"sigrok complained: {bad[:5]}"


def expect(got, want, what):
    assert got == want, f"{what}: sigrok decoded {got!r}, expected {want!r}"


def hexes(data):
    return ["%02X" % x for x in data]


def inside_breaks(results):
    """allowed(): a UART frame error inside a break condition is the break
    itself (a break is a long low, so the stop bits are missing)."""
    spans = [(ss, es) for ss, es, _, _ in anns(results, "rx-break")]
    return lambda ss, es, name, text: name == "rx-warning" and text == "Frame error" and \
        any(a <= ss and es <= b + 1 for a, b in spans)


# ----- UART -----

def check_uart_tx():
    tr = record(sc.uart_tx)
    r = sigrok.decode("uart", tr, {"tx": sc.UART_TX_PIN}, CLOCK,
                      {"baudrate": CLOCK / sc.UART_CPB})
    got = sigrok.texts(r, "tx-data")
    expect(got, hexes(b"Hi PEMU\r\n"), "uart_tx bytes")
    no_problems(r)
    return "tx " + " ".join(got)


def check_uart_rx():
    tr = record(sc.uart_rx)
    r = sigrok.decode("uart", tr, {"rx": U(sc.UART_RX_PIN - 8)}, CLOCK,
                      {"baudrate": CLOCK / sc.UART_CPB})
    got = sigrok.texts(r, "rx-data")
    expect(got, hexes([0x00, 0xFF, 0xA5, 0x3C, 0x81]), "uart_rx bytes")
    # The scenario sends byte 2 with a bad stop bit on purpose (the chip
    # must flag it): sigrok must see exactly that one frame error.
    data = anns(r, "rx-data")
    bad = [(ss, text) for ss, es, name, text in anns(r, "rx-warning")]
    assert len(bad) == 1 and data[2][0] < bad[0][0] < data[3][0], f"frame errors: {bad}"
    no_problems(r, lambda ss, es, name, text: (ss, text) == bad[0])
    return "rx " + " ".join(got) + " (frame error on byte 2, as sent)"


# ----- SPI and SD card commands -----

def check_spi():
    tr = record(sc.spi)
    r = sigrok.decode("spi", tr, {"clk": sc.SCK, "mosi": sc.MOSI, "miso": sc.MISO, "cs": sc.CS},
                      CLOCK, {"cpol": 0, "cpha": 0})
    mosi, miso = sigrok.texts(r, "mosi-data"), sigrok.texts(r, "miso-data")
    expect(mosi, hexes([0x9F, 0x00, 0x00, 0x00]), "spi MOSI")
    expect(miso, hexes([0xFF, 0xEF, 0x40, 0x18]), "spi MISO")
    no_problems(r)
    return f"host: MOSI {' '.join(mosi)} / MISO {' '.join(miso)}"


def check_spi_device():
    # CS_N (ui_in[2]) reads 0 until the controller model is attached
    tr = from_idle(record(ext.spi_device), U(2), 1)
    r = sigrok.decode("spi", tr, {"clk": U(1), "mosi": U(0), "miso": ext.SPID_MISO, "cs": U(2)},
                      CLOCK, {"cpol": 0, "cpha": 0})
    mosi = [t for _, _, _, t in anns(r, "mosi-transfer")]
    miso = [t for _, _, _, t in anns(r, "miso-transfer")]
    expect(mosi, ["9F 11 22 33", "05 00"], "spi_device MOSI transfers")
    expect(miso, ["A5 3C 0F FF", "FF FF"], "spi_device MISO transfers")
    no_problems(r)
    return f"device: MOSI {mosi} / MISO {miso}"


def check_sd_cmd():
    """SD commands in SPI mode. sigrok's sdcard_spi waits for the card's
    R1 answer after CMD0 and the scenario has no card (no MISO), so it
    cannot get past CMD0. The command token is the same 48 bits on the
    native SD bus, so sdcard_sd decodes it from CMD = MOSI, CLK = SCK;
    but on a native bus the card gets a clock after every command and
    sdcard_sd spends one rising edge on that, while here CMD8 follows CMD0
    immediately. So CMD8 is decoded from its own start (where SPI says it
    begins). Neither decoder checks CRC7, so the CRC bytes are compared
    with the SD specification's well-known values (CMD0: 0x95, CMD8 with
    argument 0x1AA: 0x87)."""
    tr = record(sc.sd_cmd)
    r = sigrok.decode("spi", tr, {"clk": sc.SCK, "mosi": sc.MOSI}, CLOCK, {"cpol": 0, "cpha": 0})
    data = anns(r, "mosi-data")
    want = [0x40, 0, 0, 0, 0, 0x95, 0x48, 0, 0, 0x01, 0xAA, 0x87]
    expect([t for *_, t in data], hexes(want), "sd_cmd bytes")
    no_problems(r)
    cmds = []
    for start in (0, data[5][1]):        # from the end of CMD0's last byte
        r2 = sigrok.decode("sdcard_sd", tr[start:], {"cmd": sc.MOSI, "clk": sc.SCK}, CLOCK)
        f = {name: text for _, _, name, text in
             anns(r2, {"field-cmd", "field-arg", "field-crc", "field-transmission"})}
        cmds.append((f["field-transmission"], f["field-cmd"], f["field-arg"], f["field-crc"]))
    expect(cmds, [("Transmission: host", "Command: GO_IDLE_STATE (0)", "Argument: 0x00000000", "CRC: 0x4a"),
                  ("Transmission: host", "Command: SEND_IF_COND (8)", "Argument: 0x000001aa", "CRC: 0x43")],
           "sdcard_sd commands")
    return "CMD0 arg 0 CRC 0x95, CMD8 arg 0x1AA CRC 0x87"


# ----- I2C -----

def check_i2c():
    # 300 more clocks: the STOP of the last (NAKed) transfer follows the
    # last host access
    tr = record(sc.i2c, after=300)
    r = sigrok.decode("i2c", tr, {"scl": sc.SCL, "sda": sc.SDA}, CLOCK)
    names = {"start", "repeat-start", "stop", "ack", "nack", "address-read",
             "address-write", "data-read", "data-write"}
    got = [t for *_, t in anns(r, names)]
    A = "ACK"
    W, R = "Write", "Read"                       # sigrok's R/W bit annotation
    want = (["Start", "Address write: 50", W, A, "Data write: 10", A, "Data write: DE", A,
             "Data write: AD", A, "Data write: BE", A, "Stop"] +
            ["Start", "Address write: 50", W, A, "Data write: 10", A, "Start repeat",
             "Address read: 50", R, A, "Data read: DE", A, "Data read: AD", A,
             "Data read: BE", "NACK", "Stop"] +
            ["Start", "Address write: 42", W, "NACK", "Stop"])
    expect(got, want, "i2c")
    no_problems(r)
    return "write 50:10 DE AD BE, read back DE AD BE, 42 NAK"


# ----- CAN -----

def crc15(bits):
    """CAN CRC-15 (ISO 11898-1, polynomial 0x4599). sigrok's can decoder
    shows the CRC field but does not check it (is_valid_crc is a TODO), so
    it is checked here from the fields sigrok decoded."""
    crc = 0
    for b in bits:
        nxt = b ^ (crc >> 14)
        crc = (crc << 1) & 0x7FFF
        if nxt:
            crc ^= 0x4599
    return crc


def can_frames(r):
    frames = []
    for ss, es, name, text in anns(r, {"sof", "id", "rtr", "ide", "dlc", "data",
                                       "crc-sequence", "ack-slot"}):
        if name == "sof":
            frames.append({"data": []})
        f = frames[-1]
        if name == "id":
            f["id"] = int(re.match(r"Identifier: (\d+)", text).group(1))
        elif name == "rtr":
            f["rtr"] = 0 if text.endswith("data frame") else 1
        elif name == "ide":
            f["ide"] = 0 if text.endswith("standard frame") else 1
        elif name == "dlc":
            f["dlc"] = int(text.split(": ")[1])
        elif name == "data":
            f["data"].append(int(text.split(": ")[1], 16))
        elif name == "crc-sequence":
            f["crc"] = int(text.split(": ")[1], 16)
        elif name == "ack-slot":
            f["ack"] = text == "ACK slot: ACK"
    for f in frames:
        bits = [0] + [(f["id"] >> (10 - i)) & 1 for i in range(11)] + [f["rtr"], f["ide"], 0] + \
               [(f["dlc"] >> (3 - i)) & 1 for i in range(4)] + \
               [(d >> (7 - i)) & 1 for d in f["data"] for i in range(8)]
        assert f["ide"] == 0 and f["crc"] == crc15(bits), f"CRC-15 wrong in {f}"
    return [(f["id"], bytes(f["data"]), f["ack"]) for f in frames]


def can_allowed(ss, es, name, text):
    # Identifier 0x7FF is in the scenarios on purpose (the highest ID, all
    # ones); ISO 11898-1 forbids standard IDs whose 7 top bits are all
    # recessive (0x7F0-0x7FF), and sigrok says so. Not a chip problem.
    return name == "warning" and text == "Identifier bits 10..4 must not be all recessive"


def check_can_tx():
    tr = record(ext.can_tx)
    # the bus as seen at RXD (the chip's TXD and the other node, wired-AND)
    r = sigrok.decode("can", from_idle(tr, U(ext.CAN_RXD - 8)), {"can_rx": U(ext.CAN_RXD - 8)},
                      CLOCK, {"nominal_bitrate": CLOCK / ext.CAN_BIT})
    got = can_frames(r)
    expect(got, [(0x123, b"PEMU", True), (0x000, b"\x00\x00\xff\xff\x00", True),
                 (0x7FF, b"", True)], "can_tx frames (id, data, acked)")
    no_problems(r, can_allowed)
    return "sent 0x123 'PEMU', 0x000 [5], 0x7FF [] - CRC-15 ok, ACKed"


def check_can_rx():
    tr = record(ext.can_rx)
    r = sigrok.decode("can", from_idle(tr, U(ext.CAN_RXD - 8)), {"can_rx": U(ext.CAN_RXD - 8)},
                      CLOCK, {"nominal_bitrate": CLOCK / ext.CAN_RX_BIT})
    got = can_frames(r)
    frames = [(0x123, b"PEMU"), (0x000, b"\x00\x00\xff\xff\x00"), (0x7FF, b""),
              (0x555, bytes(range(8))), (0x0F0, b"\x7f"), (0x3E0, b"\xff" * 8)]
    # the sending node does not acknowledge itself: every ACK is the chip's
    expect(got, [f + (True,) for f in frames], "can_rx frames (id, data, acked)")
    no_problems(r, can_allowed)
    return f"received {len(got)} frames, each ACKed by the chip"


# ----- 1-Wire -----

def check_onewire(real=False):
    if real:            # CLKDIV 49: 1 us ticks, real time at 50 MHz
        tr = record(functools.partial(ext.onewire, div=ext.OW_REAL_DIV))
        rate = CLOCK
    else:               # 1 us of protocol time = OW_US clocks: a fake sample
        tr = record(ext.onewire)    # rate of OW_US MHz makes it look real
        rate = ext.OW_US * 1e6
    r = sigrok.decode("onewire_link", tr, {"owr": ext.OW_PIN}, rate, {},
                      stack=[("onewire_network", {})])
    got = sigrok.texts(r, decoder="onewire_network")
    rom = "0xacf6e5d4c3b2a128"            # 28 A1 B2 C3 D4 E5 F6 AC, family 0x28 (DS18B20) first
    sp = ["91", "01", "4b", "46", "7f", "ff", "0c", "10", "70"]   # 0x0191 / 16 = 25.0625 C
    want = (["Reset/presence: true", "ROM command: 0x33 'Read ROM'", "ROM: " + rom] +
            ["Reset/presence: true", "ROM command: 0xcc 'Skip ROM'", "Data: 0x44"] +
            ["Reset/presence: true", "ROM command: 0x55 'Match ROM'", "ROM: " + rom,
             "Data: 0xbe"] + ["Data: 0x" + x for x in sp] +
            ["Reset/presence: true", "ROM command: 0x55 'Match ROM'", "ROM: 0x1e00000000000028",
             "Data: 0xbe", "Data: 0xff", "Data: 0xff"])
    expect(got, want, "onewire")
    temp = int(sp[1] + sp[0], 16) / 16
    assert temp == 25.0625, temp
    no_problems(r)
    return f"READ ROM {rom}, CONVERT, READ SCRATCHPAD -> {temp} C"


# ----- NEC infrared -----

def check_nec_ir(real=False):
    if real:            # CLKDIV 3514: a unit is 28,120 clocks = 562.4 us at 50 MHz
        tr = record(functools.partial(ext.nec_ir, div=ext.IR_REAL_DIV))
        rate = CLOCK
    else:               # one NEC unit (562.5 us) is IR_UNIT clocks: fake sample rate
        tr = record(ext.nec_ir)
        rate = ext.IR_UNIT / 562.5e-6
    r = sigrok.decode("ir_nec", tr, {"ir": U(ext.IR_PIN - 8)}, rate,
                      {"polarity": "active-low"})
    got = [t for *_, t in anns(r, {"addr", "addr-inv", "cmd", "cmd-inv", "repeat-code"})]
    want = ["Address: 0x04", "Address#: 0xFB", "Command: 0x08", "Command#: 0xF7", "Repeat code",
            "Address: 0x10",                     # the frame the remote cuts short on purpose
            "Address: 0xEF", "Address#: 0x10", "Command: 0x5A", "Command#: 0xA5",
            "Repeat code", "Repeat code"]
    expect(got, want, "nec_ir")
    no_problems(r)
    return "frame 04/08, repeat, (cut frame), frame EF/5A, repeat x2"


# ----- WS2812 -----

def check_ws2812():
    # ws2812.pasm at CLKDIV 5, the setting for a 50 MHz chip (120 ns ticks):
    # 1.2 us bits, a 0 is 360 ns high + 840 ns low, a 1 720 + 480 ns (WS2812
    # datasheet 350/800 and 700/600 ns, WS2812B 400/850 and 800/450 ns, each
    # +-150 ns). 3000 more clocks (60 us): the LEDs latch after >= 50 us low.
    tr = record(functools.partial(sc.ws2812, clkdiv=5), after=3000)
    r = sigrok.decode("rgb_led_ws281x", tr, {"din": sc.LED_PIN}, CLOCK,
                      {"wireorder": "grb", "textorder": "grb"})
    got = sigrok.texts(r, "rgb")
    expect(got, ["#ff005a"], "ws2812 GRB")
    expect(sigrok.texts(r, "reset"), ["RESET"], "ws2812 reset")
    no_problems(r)
    return "GRB #ff005a, then RESET"


# ----- USB low speed -----

USB_PACKETS = ["SETUP ADDR 0 EP 0", "DATA0 [ 80 06 00 01 00 00 40 00 ]", "ACK",
               "DATA1 [ FF FF FF FF ]"]


def usb_decode(tr, dp, dm):
    r = sigrok.decode("usb_signalling", tr, {"dp": dp, "dm": dm}, CLOCK,
                      {"signalling": "low-speed"},
                      stack=[("usb_packet", {"signalling": "low-speed"})])
    names = {a[0] for a in sigrok._load("usb_packet").annotations if a[0].startswith("packet-")}
    pkts = [t for *_, t in anns(r, names)]
    crcs = len(anns(r, {"crc5-ok", "crc16-ok"}))
    return r, pkts, crcs


def check_usb_tx():
    tr = record(sc.usb_ls_tx)
    r, pkts, crcs = usb_decode(tr, sc.USB_DP, sc.USB_DM)
    expect(pkts, USB_PACKETS, "usb_ls_tx packets")
    expect(crcs, 3, "usb_ls_tx CRCs checked ok")
    no_problems(r)
    return "sent " + " | ".join(pkts)


def check_usb_rx():
    tr = record(sc.usb_ls_rx)
    r, pkts, crcs = usb_decode(tr, U(sc.USB_RX_DP - 8), U(sc.USB_RX_DP - 7))
    expect(pkts, USB_PACKETS + ["IN ADDR 5 EP 1", "NAK", "DATA0 [ 02 00 0B 0C 00 00 00 00 ]"],
           "usb_ls_rx packets")
    expect(crcs, 5, "usb_ls_rx CRCs checked ok")
    no_problems(r)
    return f"received {len(pkts)} packets (SETUP ... DATA0 [02 00 0B 0C ...])"


def check_usb_device(real=False):
    """The device enumerating (usbdev.usb_device_enum): sigrok decodes the
    whole bus, packets and control transfers, from the pins alone. Real
    timing: Linux's waits (10 ms resets and 10 ms after SET_ADDRESS)."""
    from . import usbdev
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    timing = usbdev.LINUX_TIMING if real else usbdev.SHORT_TIMING
    host, fw = asyncio.run(usbdev.usb_device_enum(b, seed=11 if real else 1, timing=timing))
    r = sigrok.decode("usb_signalling", tr.samples, {"dp": usbdev.DP, "dm": usbdev.DM}, CLOCK,
                      {"signalling": "low-speed"},
                      stack=[("usb_packet", {"signalling": "low-speed"}), ("usb_request", {})])
    got = [t for *_, t in anns(r, {"request-setup-read", "request-setup-write"})]

    def spaced(h):
        return "".join(" " + h[i:i + 2].upper() for i in range(0, len(h), 2))
    want = []
    for setup, data in host.log:
        kind = "in" if int(setup[:2], 16) & 0x80 else "out"
        want.append(f"SETUP {kind}: [{spaced(setup)} ][{spaced(data)} ] : ACK")
    stalled = "SETUP in: [ C0 42 00 00 00 00 04 00 ][ ] : STALL"
    want.insert(len(want) - 1, stalled)       # it ends when the next SETUP starts
    expect(got, want, "control transfers")
    resets = anns(r, "reset", "usb_signalling")
    expect(len(resets), 2, "bus resets")
    no_problems(r)
    return f"{len(got)} control transfers, {len(resets)} resets, {len(tr.samples)} samples"



def check_usb_hid():
    """The keyboard (usbhid.usb_hid_keyboard): sigrok decodes every control
    transfer, the HID class requests included, and every key report on
    endpoint 1, from the pins alone."""
    from . import usbhid
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    host, fw = asyncio.run(usbhid.usb_hid_keyboard(b))
    r = sigrok.decode("usb_signalling", tr.samples, {"dp": usbhid.DP, "dm": usbhid.DM}, CLOCK,
                      {"signalling": "low-speed"},
                      stack=[("usb_packet", {"signalling": "low-speed"}), ("usb_request", {})])
    got = [t for *_, t in anns(r, {"request-setup-read", "request-setup-write"})]

    def spaced(h):
        return "".join(" " + h[i:i + 2].upper() for i in range(0, len(h), 2))
    want = []
    for setup, data in host.log:
        kind = "in" if int(setup[:2], 16) & 0x80 else "out"
        want.append(f"SETUP {kind}: [{spaced(setup)} ][{spaced(data)} ] : ACK")
    stalled = "SETUP in: [ C0 42 00 00 00 00 04 00 ][ ] : STALL"
    if stalled not in got:
        raise AssertionError(f"the STALLed vendor request is missing: {got[-4:]}")
    got.remove(stalled)
    expect(got, want, "control transfers")
    reports = [t for *_, t in anns(r, "request-bulk-read")]
    # sigrok's usb_request labels every non-control IN "BULK" (it does not
    # read the endpoint type); NAKed polls carry no data and are left out
    want_reports = [f"BULK in: [{spaced(p.hex())} ] : ACK" for p in host.result["reports"]]
    expect([t for t in reports if not t.endswith("NAK")], want_reports, "endpoint 1 reports")
    expect(usbhid.typed(host.result["reports"]), usbhid.TEXT, "typed text")
    no_problems(r)
    return (f"{len(got) + 1} control transfers, {len(want_reports)} key reports "
            f"typing {usbhid.TEXT!r}, {len(tr.samples)} samples")

# ----- DALI -----

def check_dali(real=False):
    # 50 Te more: sigrok ends a frame when the line has been idle a while,
    # and the last reply arrives just before the scenario returns
    if real:            # CLKDIV 1301: Te = 20,832 clocks = 416.64 us at 50 MHz
        te = 16 * (m_dali.REAL_CLKDIV + 1)
        tr = record(functools.partial(m_dali.dali, div=m_dali.REAL_CLKDIV), after=50 * te)
        rate = CLOCK
    else:               # Te (416.67 us) is DALI_TE clocks here: fake sample rate
        tr = record(m_dali.dali, after=50 * m_dali.DALI_TE)
        rate = m_dali.DALI_TE / (1 / 2400)
    r = sigrok.decode("dali", tr, {"dali": m_dali.DALI_PIN}, rate,
                      {"polarity": "active-low"})
    got = []
    for ss, es, name, text in anns(r, "raw"):
        if text.startswith("Raw data: "):
            got.append(int(text[10:], 16))
        elif text.startswith("Reply: "):
            got.append(("reply", int(text[7:], 16)))
    fwd = [(m_dali.forward(3, 0x8C, command=False), None),
           (m_dali.forward(3, m_dali.QUERY_ACTUAL_LEVEL), 0x8C),
           (m_dali.forward(3, m_dali.QUERY_STATUS), 0x04),
           (m_dali.forward(m_dali.BROADCAST, m_dali.QUERY_CONTROL_GEAR_PRESENT), 0xFF),
           (m_dali.forward(5, m_dali.QUERY_ACTUAL_LEVEL), None),
           (m_dali.forward(3, m_dali.OFF), None),
           (m_dali.forward(3, m_dali.QUERY_ACTUAL_LEVEL), 0x00),
           (m_dali.forward(3, m_dali.RECALL_MAX_LEVEL), None),
           (m_dali.forward(3, m_dali.QUERY_ACTUAL_LEVEL), 0xFE)]
    want = []
    for word, answer in fwd:
        want += [word >> 8, word & 0xFF] + ([("reply", answer)] if answer is not None else [])
    expect(got, want, "dali forward bytes and replies")
    no_problems(r)
    cmds = sigrok.texts(r, "command")
    return f"{len(fwd)} forward frames ({cmds[1]} ...), replies 8C 04 FF 00 FE"


# ----- Wiegand -----

def check_wiegand(real=False):
    if real:            # CLKDIV 49: 1 us ticks, real time at 50 MHz
        tr = record(functools.partial(m_wiegand.wiegand, div=m_wiegand.REAL_CLKDIV))
        rate = CLOCK
    else:               # one scaled microsecond is WG_US clocks: fake sample rate
        tr = record(m_wiegand.wiegand)
        rate = 1e6 * m_wiegand.WG_US
    r = sigrok.decode("wiegand", from_idle(tr, U(m_wiegand.D0_UI)),
                      {"d0": U(m_wiegand.D0_UI), "d1": U(m_wiegand.D0_UI + 1)}, rate)
    states = sigrok.texts(r, "state")
    bad26 = m_wiegand.h10301(200, 1001)
    bad26[17] ^= 1                               # the scenario's damaged frame, as sent
    frames = [m_wiegand.h10301(123, 45678), m_wiegand.wiegand34(1234, 56789), bad26]
    want = ["%d bits %s" % (len(f), "".join(map(str, f))) for f in frames]
    expect(states, want, "wiegand frames")
    return "26-bit 123/45678, 34-bit 1234/56789, 26-bit (bad parity, as sent)"


# ----- JTAG -----

def check_jtag():
    tr = record(m_jtag.jtag)
    r = sigrok.decode("jtag", from_idle(tr, U(m_jtag.TDO_UI)),
                      {"tck": m_jtag.TCK, "tms": m_jtag.TMS, "tdi": m_jtag.TDI,
                       "tdo": U(m_jtag.TDO_UI)}, CLOCK)
    got = []
    for text in sigrok.texts(r):
        m = re.match(r"(IR|DR) (TDI|TDO): [01]+ \(0x([0-9a-f]+)\), (\d+) bits", text)
        if m:
            got.append((m.group(1), m.group(2), int(m.group(3), 16), int(m.group(4))))
    scans = [("DR", 0, m_jtag.IDCODE, 32),
             ("IR", m_jtag.BYPASS_INSTR, m_jtag.IR_CAPTURE, 4),
             ("DR", 0b1011_0011_1000_1101, 0b1011_0011_1000_1101 << 1, 17),
             ("IR", m_jtag.USER_INSTR, m_jtag.IR_CAPTURE, 4),
             ("DR", 0xDEADBEEF, 0, 32),
             ("DR", 0x12345678, 0xDEADBEEF, 32),
             ("DR", 0, 0x12345678, 32)]
    want = []
    for reg, tdi, tdo, n in scans:
        want += [(reg, "TDI", tdi, n), (reg, "TDO", tdo, n)]
    expect(got, want, "jtag scans")
    no_problems(r)
    return f"IDCODE {m_jtag.IDCODE:#010x}, BYPASS, USER DEADBEEF/12345678"


# ----- MDIO -----

def check_mdio():
    tr = record(m_mdio.mdio)
    r = sigrok.decode("mdio", tr, {"mdc": m_mdio.MDC, "mdio": m_mdio.MDIO}, CLOCK)
    got = sigrok.texts(r, "decode")
    ops = [("READ", 0x0007, 1, 2), ("READ", 0xC0F1, 1, 3), ("READ", 0x0022, 3, 2),
           ("READ", 0x1556, 3, 3), ("READ", m_mdio.DEFAULTS[1], 1, 1), ("WRITE", 0x0061, 1, 4),
           ("READ", 0x0061, 1, 4), ("READ", m_mdio.DEFAULTS[4], 3, 4), ("WRITE", 0x1200, 1, 0),
           ("READ", 0x1000, 1, 0), ("WRITE", 0x8000, 1, 0), ("READ", m_mdio.DEFAULTS[0], 1, 0),
           ("READ", m_mdio.DEFAULTS[4], 1, 4)]
    want = ["%-6s %04X PHYAD: %02d REGAD: %02d" % (op + ":", v, p, reg) for op, v, p, reg in ops]
    expect(got, want, "mdio frames")
    no_problems(r)
    return f"{len(ops)} clause-22 frames (PHY IDs 0007C0F1, 00221556)"


# ----- I2S -----

def check_i2s():
    tr = record(m_i2s.i2s)
    r = sigrok.decode("i2s", tr, {"sck": m_i2s.BCLK, "ws": m_i2s.WS, "sd": m_i2s.SD}, CLOCK)
    got = [tuple(d[1]) for ss, es, name, kind, d in r if kind == "python" and d[0] == "DATA"]
    words = m_i2s.samples(m_i2s.RAM_WORDS)
    want = [("L" if k % 2 == 0 else "R", w) for k, w in enumerate(words * 3)]
    assert len(got) >= 2 * m_i2s.RAM_WORDS + 8, len(got)
    expect(got, want[:len(got)], "i2s samples")
    no_problems(r)
    return f"{len(got)} samples, L/R in order across two ring wraps"


# ----- SWD -----

def check_swd():
    tr = record(ext.swd)
    r = sigrok.decode("swd", tr, {"swclk": ext.SWCLK, "swdio": ext.SWDIO}, CLOCK)
    got = [t for *_, t in anns(r, {"reset", "read", "write", "ack", "data", "parity"})]
    ok = "OK"
    tx = [("IDCODE", 0x2BA01477), ("W CTRL/STAT", 0x50000000), ("R CTRL/STAT", 0xF0000000),
          ("W SELECT", 0xF0), ("R APc", 0), ("RDBUFF", 0x24770011), ("W SELECT", 0),
          ("W AP4", 0x20000000), ("W APc", 0xCAFEF00D), ("W AP4", 0x20000004),
          ("W APc", 0x12345678), ("W AP4", 0x20000000), ("R APc", 0x24770011),
          ("RDBUFF", 0xCAFEF00D), ("W AP4", 0x20000004), ("R APc", 0xCAFEF00D),
          ("RDBUFF", 0x12345678)]
    want = ["LINERESET"]
    for req, data in tx:
        want += [req, ok, "0x%08x" % data]
    # (R APc is a posted read: its data phase carries the previous AP read)
    expect(got, want, "swd transactions")
    assert ext.SwdTarget.IDCODE == 0x2BA01477 and ext.SwdTarget.AP_IDR == 0x24770011
    no_problems(r)
    return "line reset, IDCODE 2BA01477, power-up, AP IDR, mem write/read CAFEF00D 12345678"


# ----- PS/2 -----

def check_ps2():
    tr = record(ext.ps2)
    r = sigrok.decode("ps2", tr, {"clk": ext.PS2_CLK, "data": ext.PS2_DATA}, CLOCK)
    got = [int(t.split(": ")[1], 16) for *_, t in anns(r, "word")]
    # keyboard: 1C F0 1C; host: ED, kbd FA; host 07, kbd FA; host F2, kbd FA AB 83
    expect(got, [0x1C, 0xF0, 0x1C, 0xED, 0xFA, 0x07, 0xFA, 0xF2, 0xFA, 0xAB, 0x83], "ps2 bytes")
    expect(len(anns(r, "parity-ok")), len(got), "ps2 parity ok")
    no_problems(r)
    return "keys 1C F0 1C; host ED 07 F2 -> FA FA FA AB 83"


# ----- DHT22 -----

def check_dht22():
    # CLKDIV 49: 1 us ticks, real time at 50 MHz
    tr = record(functools.partial(ext.dht22, us=ext.DHT_REAL_US))
    r = sigrok.decode("am230x", tr, {"sda": ext.DHT_PIN}, CLOCK, {"device": "am230x"})
    got = [t for *_, t in anns(r, {"humidity", "temperature", "checksum"})]
    expect(got, ["Humidity: 65.2 %", "Temperature: -10.1 °C", "Checksum: OK"] * 2, "dht22")
    expect(sigrok.texts(r, "byte"), ["Byte: 0x%02x" % x for x in [0x02, 0x8C, 0x80, 0x65, 0x73]] * 2,
           "dht22 bytes")
    no_problems(r)
    return "2 readings: 65.2 %RH, -10.1 C, checksum OK"


# ----- DMX512 -----

def check_dmx():
    # CLKDIV 24: 200 clocks a bit = 4 us at 50 MHz, the real 250 kbaud
    tr = record(functools.partial(ext.dmx_rx, div=ext.DMX_REAL_DIV))
    r = sigrok.decode("uart", from_idle(tr, U(ext.DMX_PIN - 8)), {"rx": U(ext.DMX_PIN - 8)},
                      CLOCK, {"baudrate": 250000, "stop_bits": 2.0},
                      stack=[("dmx512", {})])
    frames = [[0] + [(17 * k + 3) & 255 for k in range(1, 24)],
              [0] + [(255 - 9 * k) & 255 for k in range(1, 24)]]
    got = [t for *_, t in anns(r, {"break", "startcode", "chan_data"}, decoder="dmx512")]
    want = []
    for f in frames:
        want += ["BREAK", "STARTCODE %d" % f[0]] + ["CHANNEL %d: %d" % (k, v) for k, v in
                                                    enumerate(f[1:], 1)]
    expect(got, want, "dmx512")
    no_problems(r, inside_breaks(r))
    return "2 packets of 23 channels after BREAK/MAB; chip kept ch 5-8"


# ----- LIN -----

def check_lin():
    tr = record(m_lin.lin)
    r = sigrok.decode("uart", tr, {"rx": m_lin.LIN_PIN}, CLOCK, {"baudrate": CLOCK / m_lin.LIN_BIT},
                      stack=[("lin", {"version": 2})])
    got = [t for *_, t in anns(r, {"data", "control", "error", "inline_error"}, decoder="lin")]
    pid10, bad = m_lin.NODE_PID, m_lin.NODE_PID ^ 0x80

    def frame(p, data=()):
        out = ["Break condition", "Sync", "ID: %02X Parity: %d (%s)" %
               (p & 0x3F, p >> 6, "ok" if m_lin.pid_ok(p) else "bad")]
        out += ["Data: 0x%02X" % d for d in data]
        if data:
            out.append("Checksum: 0x%02X" % m_lin.checksum(p, data))
        return out

    a = [0x12, 0x00, 0xFF, 0x80]
    b8 = [0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF]
    want = (frame(bad)[:2] + ["P != 1"] + frame(bad)[2:] +      # bad parity, on purpose
            frame(m_lin.pid(0x22), [0x00, 0x00, 0x5A, 0xFF]) + frame(m_lin.pid(0x23)) +
            frame(pid10, a) + frame(pid10, b8) + frame(pid10))
    expect(got, want, "lin")
    assert m_lin.checksum(pid10, a) == 0x1D
    bad_spans = [(ss, es) for ss, es, name, t in anns(r, "error", decoder="lin")]

    def allowed(ss, es, name, text):
        return (name in ("error", "inline_error") and text in ("P != 1", "ID: 10 Parity: 3 (bad)")) \
            or inside_breaks(r)(ss, es, name, text)

    no_problems(r, allowed)
    assert len(bad_spans) == 1
    return "headers 10(bad parity, flagged), 22, 23, 10; node answered 12 00 FF 80 + 1D, then 8 bytes + EB"


# ----- S.BUS -----

def check_sbus(real=False):
    # 100 kbaud, 8E2, inverted line (idles low)
    if real:            # CLKDIV 49: 500 clocks a bit = 10 us at 50 MHz
        tr = record(functools.partial(m_sbus.sbus, clkdiv=m_sbus.REAL_CLKDIV))
        rate = CLOCK
    else:               # CLKDIV 4: 50 clocks a bit stand for 10 us: fake 5 MHz
        tr = record(m_sbus.sbus)
        rate = m_sbus.TICKS_PER_BIT * 5 / 10e-6
    r = sigrok.decode("uart", from_idle(tr, U(m_sbus.SBUS_PIN - 8), 0), {"rx": U(m_sbus.SBUS_PIN - 8)},
                      rate,
                      {"baudrate": 100000, "parity": "even", "stop_bits": 2.0, "invert_rx": "yes"},
                      stack=[("sbus_futaba", {})])
    frames = [m_sbus.pack_frame(m_sbus.A),
              m_sbus.pack_frame(m_sbus.B, m_sbus.FLAG_CH17 | m_sbus.FLAG_LOST | m_sbus.FLAG_FAILSAFE),
              m_sbus.pack_frame(m_sbus.A), m_sbus.pack_frame(m_sbus.C, m_sbus.FLAG_CH18)]
    data = anns(r, "rx-data")
    expect([int(t, 16) for *_, t in data], sum(frames, []), "sbus bytes")
    # frame 2 byte 7 goes out with a wrong parity bit on purpose
    perr = anns(r, "rx-parity-err")
    k = 2 * 25 + 7
    assert len(perr) == 1 and data[k][0] <= perr[0][0] <= data[k + 1][0], perr
    chans = []
    for ss, es, name, text in anns(r, {"header", "proportional"}, decoder="sbus_futaba"):
        if name == "header":
            chans.append([])
        else:
            chans[-1].append(int(text))
    expect([c for i, c in enumerate(chans) if i != 2], [m_sbus.A, m_sbus.B, m_sbus.C], "sbus channels")
    flags = [t for *_, t in anns(r, {"digital", "framelost", "failsafe"}, decoder="sbus_futaba")]
    frame3 = (data[2 * 25][0], data[3 * 25][0])

    def allowed(ss, es, name, text):
        return (name == "rx-parity-err" and ss == perr[0][0]) or \
            (name == "warning" and frame3[0] <= ss < frame3[1])
    no_problems(r, allowed)
    return f"4 frames, channels A/B/C match, flags {flags[:4]}..., parity error at frame 2 byte 7 (as sent)"


# ----- MIDI -----

def check_midi():
    tr = record(ext.midi_synth)
    r = sigrok.decode("uart", from_idle(tr, U(MIDI_PIN - 8)), {"rx": U(MIDI_PIN - 8)}, CLOCK,
                      {"baudrate": CLOCK / sc.UART_CPB}, stack=[("midi", {})])
    sent = [0x90, 60, 100, 0x80, 60, 0, 0x90, 12, 90, 0x80, 12, 0, 0x90, 60, 100, 0xF8, 64, 100,
            67, 100, 0x80, 64, 0, 67, 0, 0x90, 60, 0]
    expect(sigrok.texts(r, "rx-data"), hexes(sent), "midi bytes")
    got = sigrok.texts(r, decoder="midi")
    on = "Channel 1: note on (note = %d '%s', velocity = %d)"
    off = "Channel 1: note off (note = %d '%s', velocity = %d)"
    want = [on % (60, "C4", 100), off % (60, "C4", 0), on % (12, "C0", 90), off % (12, "C0", 0),
            on % (60, "C4", 100), "System Realtime: timing clock", on % (64, "E4", 100),
            on % (67, "G4", 100), off % (64, "E4", 0), off % (67, "G4", 0), off % (60, "C4", 0)]
    expect(got, want, "midi messages")
    no_problems(r)
    return "C4 on/off, C0 on/off, C4+E4+G4 chord (running status, clock byte inside), all off"


# ----- quadrature encoder -----

def check_encoder():
    tr = record(ext.encoder)
    # A and B read 1 for one clock when they are attached; start at 00
    k = next(i for i, v in enumerate(tr) if (v >> U(0)) & 3 == 0)
    r = sigrok.decode("graycode", tr[k:], {"d0": U(0), "d1": U(1)}, CLOCK)
    got = [int(t) for t in sigrok.texts(r, "count")]
    pos, want = 0, [0]
    for move in [37, -50, 5, -1, 1]:
        for _ in range(abs(move)):
            pos += 1 if move > 0 else -1
            want.append(pos)
    # graycode annotates a count when the next edge ends it, so the final
    # position (-8) is never annotated: compare up to the one before
    expect(got, want[:-1], "encoder counts")
    expect(want[-1], -8, "final position")
    no_problems(r)
    return f"{len(want) - 1} steps (+37 -50 +5 -1 +1), count path matches, ends at {want[-1]}"


# ----- the list -----

CHECKS = [
    # (protocol, scenario, decoder, check)
    ("UART TX", "uart_tx", "uart", check_uart_tx),
    ("UART RX", "uart_rx", "uart", check_uart_rx),
    ("SPI host", "spi", "spi", check_spi),
    ("SPI device", "spi_device", "spi", check_spi_device),
    ("SD card cmds", "sd_cmd", "spi + sdcard_sd", check_sd_cmd),
    ("I2C", "i2c", "i2c", check_i2c),
    ("CAN TX", "can_tx", "can", check_can_tx),
    ("CAN RX", "can_rx", "can", check_can_rx),
    ("1-Wire", "onewire", "onewire_link > onewire_network", check_onewire),
    ("NEC IR", "nec_ir", "ir_nec", check_nec_ir),
    ("WS2812", "ws2812", "rgb_led_ws281x", check_ws2812),
    ("USB LS TX", "usb_ls_tx", "usb_signalling > usb_packet", check_usb_tx),
    ("USB LS RX", "usb_ls_rx", "usb_signalling > usb_packet", check_usb_rx),
    ("USB LS device", "usb_device_enum", "usb_signalling > usb_packet > usb_request",
     check_usb_device),
    ("USB HID keyboard", "usb_hid_keyboard", "usb_signalling > usb_packet > usb_request",
     check_usb_hid),
    ("DALI", "more.dali.dali", "dali", check_dali),
    ("Wiegand", "more.wiegand.wiegand", "wiegand", check_wiegand),
    ("JTAG", "more.jtag.jtag", "jtag", check_jtag),
    ("MDIO", "more.mdio.mdio", "mdio", check_mdio),
    ("I2S", "more.i2s.i2s", "i2s", check_i2s),
    ("SWD", "swd", "swd", check_swd),
    ("PS/2", "ps2", "ps2", check_ps2),
    ("DHT22", "dht22", "am230x", check_dht22),
    ("DMX512", "dmx_rx", "uart > dmx512", check_dmx),
    ("LIN", "more.lin.lin", "uart > lin", check_lin),
    ("S.BUS", "more.sbus.sbus", "uart > sbus_futaba", check_sbus),
    ("MIDI", "midi_synth", "uart > midi", check_midi),
    ("Quadrature", "encoder", "graycode", check_encoder),
]

# The real-speed variants of the six checks that CHECKS runs time-scaled
# (each takes 10 s to a few minutes on the model). The other three
# timing-sensitive checks (WS2812, DHT22, DMX512) are real-speed in CHECKS.
REAL_TIMING = [
    (proto + " real", scen, pd, functools.partial(fn, real=True))
    for proto, scen, pd, fn in CHECKS
    if fn in (check_onewire, check_nec_ir, check_dali, check_wiegand, check_sbus, check_usb_device)
]


def checks(timing="fast"):
    """fast: CHECKS; real: REAL_TIMING; all: both; stacked: the stacked
    device decoders (pemu.stacked), a separate set."""
    if timing == "stacked":
        from . import stacked
        return stacked.STACKED
    return {"fast": CHECKS, "real": REAL_TIMING, "all": CHECKS + REAL_TIMING}[timing]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--timing", choices=["fast", "real", "all", "stacked"], default="fast",
                    help="fast: the 28 checks; real: the 6 real-speed variants; all: both; "
                         "stacked: the 12 stacked device decoders (a separate count)")
    timing = ap.parse_args(argv).timing
    todo = checks(timing)
    failed = 0
    t0 = time.time()
    for proto, scen, pd, fn in todo:
        try:
            summary = fn()
            print(f"PASS  {proto:13} {scen:21} {pd:30} {summary}")
        except Exception as exc:                     # noqa: BLE001 - report every failure
            failed += 1
            print(f"FAIL  {proto:13} {scen:21} {pd:30} {type(exc).__name__}: {exc}")
    what = "stacked decoders: " if timing == "stacked" else ""
    print(f"{what}{len(todo) - failed}/{len(todo)} passed in {time.time() - t0:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
