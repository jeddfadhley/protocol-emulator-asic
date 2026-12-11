"""The real-hardware TX/RX tools (docs/board-txrx.md) end to end on the
reference model behind the fake serial bridge of test_fpga_host, with pin
models of each peer (pemu.devmodels) standing in for the stock firmware's
wire behaviour and USB printout. Every run must leave a witness that holds.
"""

import io
import json

import pytest

import test_fpga_host as tfh
from pemu import devmodels, fpga, swd_rp2040, swd_target


@pytest.fixture
def link():
    return fpga.SerialLink(ser=tfh.FakeBridge())


def evidence(tmp_path):
    from pemu import witness
    problems, _ = witness.check(str(tmp_path), decode=False)
    assert not problems, problems
    with open(tmp_path / "run.json") as f:
        return json.load(f)


# ---------------------------------------------------------------- SWD

def rp2040(link, instances=(0, 1, 0xF)):
    dps = [devmodels.Rp2040SwdModel(swd_rp2040.SWCLK, swd_rp2040.SWDIO, instance=i)
           for i in instances]
    link.ser.spi.gpio_devs.extend(dps)
    return dps


def test_swd_rp2040_multidrop(link, tmp_path):
    core0, core1, rescue = rp2040(link)
    out = io.StringIO()
    rc = swd_rp2040.main(["--khz", "6250", "--out", str(tmp_path), "--peer-fw-sha", "ab" * 32],
                         link=link, out=out)
    text = out.getvalue()
    assert rc == 0, text
    assert "core 0: TARGETSEL 0x01002927, DPIDR 0x0bc12477" in text
    assert "control (no such DP): TARGETSEL 0x71002927, DPIDR read: no response" in text
    assert "core 1: TARGETSEL 0x11002927, DPIDR 0x0bc12477" in text
    assert "TARGETID 0x01002927, DLPIDR 0x00000001 (instance 0)" in text
    assert "word at 0x00000010 = 0x0301754d ('M' 'u' 0x01, bootrom version 3)" in text
    assert not core0.errors and not core1.errors
    assert all(not ok for v, ok in rescue.targetsels)        # the rescue DP never answered
    ev = evidence(tmp_path)
    assert ev["result"]["go"] and ev["peer"]["image_sha256"] == "ab" * 32


def test_swd_no_target_is_no_go(link, tmp_path):
    out = io.StringIO()
    rc = swd_rp2040.run(link, out, [], khz=6250, out_dir=str(tmp_path))
    assert rc == 1 and "NO-GO" in out.getvalue()
    assert not evidence(tmp_path)["result"]["go"]


def test_swd_non_multidrop_target_is_no_go(link, tmp_path):
    """A plain SW-DP (no TARGETSEL, e.g. an STM32F1) does not pass the
    RP2040 multidrop checks: NO-GO, not a false GO."""
    from pemu.periph_ext import SwdTarget
    link.ser.spi.gpio_devs.append(SwdTarget(swd_rp2040.SWCLK, swd_rp2040.SWDIO))
    rc = swd_rp2040.run(link, io.StringIO(), [], khz=6250, out_dir=str(tmp_path), target="rp2040")
    assert rc == 1


class Stm32Swd:
    """A single-drop SW-DP (pemu.periph_ext.SwdTarget) with an STM32F1's
    DPIDR and DBGMCU_IDCODE."""

    @staticmethod
    def make(dpidr=0x1BA01477, idcode=0x20036410):
        from pemu.periph_ext import SwdTarget
        t = SwdTarget(swd_target.SWCLK, swd_target.SWDIO)
        t.IDCODE = dpidr
        t.mem[swd_target.DBGMCU_IDCODE] = idcode
        return t


def test_swd_stm32_blue_pill(link, tmp_path):
    t = Stm32Swd.make()
    link.ser.spi.gpio_devs.append(t)
    out = io.StringIO()
    rc = swd_target.main(["--khz", "6250", "--expect", "0x1BA01477", "--expect-devid", "0x410",
                          "--out", str(tmp_path)], link=link, out=out)
    text = out.getvalue()
    assert rc == 0, text
    assert "DPIDR 0x1ba01477: designer 0x23b (ARM), version 1" in text
    assert "DEV_ID 0x410 (STM32F10x medium density (F103C8/CB)), REV_ID 0x2003" in text
    assert not t.errors
    assert evidence(tmp_path)["result"]["target"] == "stm32"


def test_swd_stm32_clone_is_go_and_recorded(link, tmp_path):
    """A clone (another DPIDR) passes on the ARM structure and is recorded;
    with --expect for the genuine part it is NO-GO."""
    link.ser.spi.gpio_devs.append(Stm32Swd.make(dpidr=0x2BA01477, idcode=0x13030410))
    assert swd_target.run(link, io.StringIO(), [], khz=6250, out_dir=str(tmp_path / "a")) == 0
    assert json.load(open(tmp_path / "a" / "run.json"))["result"]["dpidr"] == 0x2BA01477
    assert swd_target.run(link, io.StringIO(), [], khz=6250, out_dir=str(tmp_path / "b"),
                          expect=0x1BA01477) == 1


# ---------------------------------------------------------------- JTAG

from pemu import jtag_target  # noqa: E402


def tap_chain(link, codes, tdo_delay=1):
    chain = devmodels.TapChain(codes, jtag_target.TCK, jtag_target.TMS, jtag_target.TDI, tdo_delay)
    link.ser.spi.ui_devs.append((chain, jtag_target.TDO_IN - 8))
    return chain


def test_jtag_stm32_chain(link, tmp_path):
    """Two TAPs like an STM32F103: boundary scan (TDI side) and the Cortex-M3 DP."""
    chain = tap_chain(link, [0x16410041, 0x3BA00477])
    out = io.StringIO()
    rc = jtag_target.main(["--khz", "3125", "--expect", "0x3BA00477", "--expect", "0x16410041",
                           "--seed", "5", "--out", str(tmp_path)], link=link, out=out)
    text = out.getvalue()
    assert rc == 0, text
    assert "2 TAP(s)" in text and "delayed by 2 bit(s)" in text
    r = evidence(tmp_path)["result"]
    assert r["chain"] == [0x3BA00477, 0x16410041]       # nearest TDO first
    assert all(not t.errors for t in chain.taps)


def test_jtag_wrong_part_is_no_go(link, tmp_path):
    tap_chain(link, [0x120034E5])
    out = io.StringIO()
    rc = jtag_target.run(link, out, [], expect=(0x3BA00477,), khz=3125, seed=1, out_dir=str(tmp_path))
    assert rc == 1 and "0x120034e5" in out.getvalue()


def test_jtag_bypass_only_tap(link, tmp_path):
    """A TAP without IDCODE shows as one 0 bit and still counts in BYPASS."""
    tap_chain(link, [None, 0x3BA00477])
    rc = jtag_target.run(link, io.StringIO(), [], khz=3125, seed=2, out_dir=str(tmp_path))
    assert rc == 0
    assert evidence(tmp_path)["result"]["chain"] == [0x3BA00477, None]


def test_jtag_nothing_wired_is_no_go(link, tmp_path):
    rc = jtag_target.run(link, io.StringIO(), [], khz=3125, seed=2, out_dir=str(tmp_path))
    assert rc == 1


# ---------------------------------------------------------------- SPI

from pemu import spi_rp2040  # noqa: E402
from pemu.scenarios import CS, MISO, MOSI, SCK  # noqa: E402


class ModelLines:
    """The peer's USB printout: lines the peer model has printed; waiting
    for one advances the model's time."""

    def __init__(self, link, dev, step=200e-6, budget=4000):
        self.link, self.dev, self.step, self.budget = link, dev, step, budget
        self.k = 0
        self.transcript = []

    def readline(self, timeout=5.0):
        for _ in range(self.budget):
            if self.k < len(self.dev.lines):
                ln = self.dev.lines[self.k]
                self.k += 1
                self.transcript.append(ln)
                return ln
            self.link.ser.sleep(self.step)
        return None


def test_spi_controller_into_pico_spi_slave(link, tmp_path):
    dev = devmodels.Pl022Slave(SCK, MOSI, MISO, CS)
    link.ser.spi.gpio_devs.append(dev)
    out = io.StringIO()
    rc = spi_rp2040.main(["controller", "--rates", "3125", "--pages", "1", "--seed", "11",
                          "--out", str(tmp_path)], link=link, out=out, lines=ModelLines(link, dev))
    text = out.getvalue()
    assert rc == 0, text
    assert "0 MOSI byte errors; MISO ~i: 0 byte errors" in text
    ev = evidence(tmp_path)
    assert ev["pages"][0]["peer_received"] == ev["pages"][0]["sent"]
    assert ev["peer"]["firmware"].endswith("spi_slave")
    assert (tmp_path / "logs" / "peer.txt").exists()


def test_spi_device_from_pico_spi_master(link, tmp_path):
    ctl = devmodels.Pl022Master(spi_rp2040.DEV_MISO, half=25, period=20_000, first=1_000)
    for k, port in enumerate(ctl.ports()):                  # CSn JC3, SCK JC2, MOSI JC1
        link.ser.spi.ui_devs.append((port, (spi_rp2040.DEV_IN - 8) + (2, 1, 0)[k]))
    out = io.StringIO()
    rc = spi_rp2040.main(["device", "--pages", "1", "--seed", "4", "--out", str(tmp_path)],
                         link=link, out=out, lines=ModelLines(link, ctl, budget=20000))
    text = out.getvalue()
    assert rc == 0, text
    ev = evidence(tmp_path)
    assert ev["pages"][0]["received"] == bytes(range(256)).hex()
    assert ev["peer"]["firmware"].endswith("spi_master")


def test_spi_controller_miswired_is_no_go(link, tmp_path):
    dev = devmodels.Pl022Slave(SCK, MISO, MOSI, CS)        # MOSI and MISO swapped
    link.ser.spi.gpio_devs.append(dev)
    rc = spi_rp2040.run(link, io.StringIO(), [], rates=[3125], pages=1, seed=1,
                        lines=ModelLines(link, dev, budget=300), out_dir=str(tmp_path))
    assert rc == 1


# ---------------------------------------------------------------- CAN

from pemu import can_peer  # noqa: E402
from pemu.periph_ext import CanBus, CanNode  # noqa: E402


class ModelCanPeer:
    """The bridge's controller as a pemu.periph_ext.CanNode on the bus;
    its log in candump -L format."""

    def __init__(self, link, rate=500_000, ack=True):
        self.link = link
        self.node = CanNode(round(50e6 / rate), ack=ack, name="peer")
        link.ser.spi.ui_devs.append((CanBus(can_peer.TXD, [self.node]), can_peer.RXD - 8))
        self.log = []

    def collect(self, seconds):
        self.link.ser.sleep(0.001)
        self.log = [f"(0.000000) can0 {i:03X}#{d.hex().upper()}" for i, d in self.node.frames]
        return can_peer.parse_candump("\n".join(self.log))

    def send(self, frame):
        self.node.queue.append(frame)
        self.log.append(f"sent {can_peer.fmt(frame)}")


def test_can_tx_acked_and_logged(link, tmp_path):
    p = ModelCanPeer(link)
    out = io.StringIO()
    rc = can_peer.main(["tx", "--frames", "4", "--seed", "3", "--out", str(tmp_path)],
                       link=link, out=out, peer_obj=p)
    text = out.getvalue()
    assert rc == 0, text
    assert text.count("dominant (ACKed)") == 4 and not p.node.errors
    ev = evidence(tmp_path)
    assert ev["result"]["peer_logged"] == ev["result"]["frames"]
    assert ev["peer"]["bus"] == "transceiver"


def test_can_tx_no_peer_ack_is_no_go(link, tmp_path):
    p = ModelCanPeer(link, ack=False)
    rc = can_peer.run(link, io.StringIO(), [], direction="tx", n=2, seed=1, peer_obj=p, out_dir=str(tmp_path))
    assert rc == 1 and evidence(tmp_path)["result"]["not_acked"] == 2


def test_can_tx_from_a_candump_file(link, tmp_path):
    p = ModelCanPeer(link)
    log = tmp_path.parent / "candump.log"
    frames = can_peer.frames_for(9, 3)

    def write_log():                       # the owner saves candump -t z output
        p.collect(0)
        log.write_text("".join(f"  (000.000100)  can0  {i:03X}   [{len(d)}]  "
                               f"{' '.join('%02X' % b for b in d)}\n" for i, d in p.node.frames))
    rc = can_peer.run(link, io.StringIO(), [], direction="tx", n=3, seed=9, peer_log=str(log), wait=write_log,
                      out_dir=str(tmp_path / "w"), bus="logic-level")
    assert rc == 0
    ev = json.load(open(tmp_path / "w" / "run.json"))
    assert ev["result"]["peer_logged"] == [can_peer.fmt(f) for f in frames]
    assert "not supported by can2040 upstream" in (tmp_path / "w" / "README.md").read_text()


def test_can_rx_decoded_and_acked(link, tmp_path):
    p = ModelCanPeer(link)
    p.node.do_ack = False
    out = io.StringIO()
    rc = can_peer.main(["rx", "--frames", "4", "--seed", "5", "--out", str(tmp_path)],
                       link=link, out=out, peer_obj=p)
    text = out.getvalue()
    assert rc == 0, text
    assert p.node.acked == [True] * 4                   # Chronium drove every ACK slot
    assert "0 missing, 0 repeated" in text


def test_candump_formats():
    assert can_peer.parse_candump("(1.0) can0 123#DEADBEEF\n(1.1) can0 7FF#\n(1.2) can0 12345678#00") == \
        [(0x123, bytes.fromhex("DEADBEEF")), (0x7FF, b"")]
    assert can_peer.parse_candump("  (000.000000)  can0  1A5   [2]  01 02\n") == [(0x1A5, b"\x01\x02")]


class Stm32CanSerial:
    """The Blue Pill's USART1 text from the STM32_CAN example Read, made from
    the model node's received frames (hex without leading zeros, as
    Serial.print(x, HEX) prints)."""

    def __init__(self, p):
        self.p, self.k, self.transcript = p, 0, []

    def readline(self, timeout=1.0):
        self.p.link.ser.sleep(0.0005)
        if self.k >= len(self.p.node.frames):
            return None
        i, d = self.p.node.frames[self.k]
        self.k += 1
        ln = f"Channel:0 Standard ID:{i:X} DLC: {len(d)} buf: " + " ".join(f"0x{b:X}" for b in d)
        self.transcript.append(ln)
        return ln


def test_can_tx_into_blue_pill_read_example(link, tmp_path):
    p = ModelCanPeer(link)
    sp = can_peer.SerialLogPeer(Stm32CanSerial(p))
    out = io.StringIO()
    rc = can_peer.main(["tx", "--frames", "3", "--seed", "8", "--out", str(tmp_path)],
                       link=link, out=out, peer_obj=sp)
    assert rc == 0, out.getvalue()
    ev = evidence(tmp_path)
    assert "STM32_CAN" in ev["peer"]["firmware"]
    assert ev["result"]["peer_logged"] == ev["result"]["frames"]


def test_stm32can_format():
    t = "Channel:0 Standard ID:1A5 DLC: 3 buf: 0x3 0x41 0xFF\nChannel:0 Standard ID:7 DLC: 0 buf: \n" \
        "Channel:0 Extended ID:1AC32CF5 DLC: 1 buf: 0x0\n"
    assert can_peer.parse_stm32can(t) == [(0x1A5, b"\x03\x41\xff"), (0x7, b"")]


# ---------------------------------------------------------------- UART RX rerun

from pemu import uart_debugprobe, xiao_uart  # noqa: E402


class FakeProbeSerial:
    """debugprobe's CDC UART on the model: bytes written go out of a PL011."""

    def __init__(self, tx):
        self.tx = tx

    def write(self, data):
        self.tx.queue.extend(data)

    def flush(self):
        pass

    def close(self):
        pass


def test_uart_debugprobe_rerun(link, tmp_path):
    def sender(baud, total):
        tx = devmodels.Pl011Tx(baud)
        link.ser.spi.ui_devs[:] = [(tx, xiao_uart.HW_RX_PIN - 8)]
        return uart_debugprobe.DebugprobeSender(None, baud, total, ser=FakeProbeSerial(tx),
                                                sleep=link.ser.sleep)
    old = xiao_uart.REV_BLOCK
    xiao_uart.REV_BLOCK = 256
    try:
        out = io.StringIO()
        rc = uart_debugprobe.main(["--bytes", "300", "--rates", "1562500", "--out", str(tmp_path)],
                                  link=link, out=out, sender=sender)
    finally:
        xiao_uart.REV_BLOCK = old
    assert rc == 0, out.getvalue()
    ev = evidence(tmp_path)
    assert ev["rates"][0]["chip_pin"] == 9 and ev["rates"][0]["stray_bytes"] == 0
    assert "debugprobe" in ev["peer"]["firmware"]
    assert "2026-12-09-xiao-uart-hw-reverse" in (tmp_path / "README.md").read_text()


# ---------------------------------------------------------------- PS/2

from pemu import ps2_peer  # noqa: E402
from pemu.periph_ext import Ps2Keyboard  # noqa: E402


class LateKeyboard(Ps2Keyboard):
    """Starts typing `delay` clocks after the first step (once Chronium is
    set up), as a person or the ps2dev example's one-second timer would."""

    def __init__(self, keys, delay=60_000):
        super().__init__(ps2_peer.DATA, ps2_peer.CLK, half=40 * 2, us=2)
        self.later, self.delay = list(keys), delay

    def step(self, wires):
        self.delay -= 1
        if self.delay == 0:
            self.queue += self.later
        return super().step(wires)


def keyboard(link, keys):
    kb = LateKeyboard(keys)
    link.ser.spi.gpio_devs.append(kb)
    return kb


def test_ps2_ps2dev_style_keyboard(link, tmp_path):
    kb = keyboard(link, [0x16, 0xF0, 0x16])
    out = io.StringIO()
    rc = ps2_peer.main(["--seconds", "0.2", "--leds", "0x07", "--out", str(tmp_path)],
                       link=link, out=out, div=1)
    text = out.getvalue()
    assert rc == 0, text
    assert kb.leds == 0x07 and kb.received == [0xED, 0x07, 0xFF, 0xF2] and not kb.errors
    assert "reset 0xFF: line ACK, replies FA AA" in text
    assert "ps2dev" in evidence(tmp_path)["peer"]["firmware"]


def test_ps2_typed_word(link, tmp_path):
    keys = []
    for ch in "pemu":
        keys += [ps2_peer.SET2[ch], 0xF0, ps2_peer.SET2[ch]]
    keyboard(link, keys)
    out = io.StringIO()
    rc = ps2_peer.main(["--text", "pemu", "--seconds", "0.3", "--out", str(tmp_path)],
                       link=link, out=out, div=1)
    assert rc == 0, out.getvalue()
    assert "ps2x2pico" in evidence(tmp_path)["peer"]["firmware"]


def test_ps2_wrong_word_is_no_go(link, tmp_path):
    keyboard(link, [0x1C, 0xF0, 0x1C])
    rc = ps2_peer.run(link, io.StringIO(), [], text="b", seconds=0.2, out_dir=str(tmp_path), div=1)
    assert rc == 1


def test_ps2_nothing_wired_is_no_go(link, tmp_path):
    rc = ps2_peer.run(link, io.StringIO(), [], seconds=0.1, out_dir=str(tmp_path), div=1)
    assert rc == 1


# ---------------------------------------------------------------- CLI

@pytest.mark.parametrize("mod", ["swd_target", "swd_rp2040", "jtag_target", "spi_rp2040", "can_peer",
                                 "ps2_peer", "uart_debugprobe"])
def test_commands_have_help(mod, capsys):
    import importlib
    m = importlib.import_module("pemu." + mod)
    with pytest.raises(SystemExit) as e:
        m.main(["--help"])
    assert e.value.code == 0
    text = capsys.readouterr().out
    assert "--bit" in text and "--out" in text and "--port" in text and "--peer-fw-sha" in text


# ---------------------------------------------------------------- Ethernet (real port)

from pemu import eth_port  # noqa: E402


def pcap_file(path, frames):
    import struct as st
    data = st.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    for f in frames:
        data += st.pack("<IIII", 0, 0, len(f), len(f)) + f
    path.write_bytes(data)


def test_eth_port_ping_through_a_real_port(link, tmp_path):
    from pemu import eth
    req = eth.icmp_echo_request(b"\x02\x00\x00\x00\x00\x01", eth.DEFAULT_MAC, (192, 168, 7, 1),
                                eth.DEFAULT_IP)
    rep = eth.respond(req)
    assert rep is not None
    pcap_file(tmp_path / "eth.pcap", [req, rep] * 3)
    (tmp_path / "ping.txt").write_text("3 packets transmitted, 3 packets received, 0.0% packet loss\n")

    def fake_serve(chip, seconds, log):
        log("rx   98 bytes IPv4 echo request -> reply")
        return {"frames": 3, "fcs_bad": 0, "arp": 0, "echo_requests": 3, "replies": 3}
    out = io.StringIO()
    rc = eth_port.main(["--seconds", "0", "--ping-log", str(tmp_path / "ping.txt"),
                        "--pcap", str(tmp_path / "eth.pcap"), "--peer-os", "macOS 14.5",
                        "--peer-nic", "USB 10/100", "--amplitude-v", "1.5",
                        "--out", str(tmp_path / "w")], link=link, out=out, serve_fn=fake_serve)
    assert rc == 0, out.getvalue()
    w = tmp_path / "w"
    from pemu import witness
    assert not witness.check(str(w), decode=False)[0]
    assert (w / "captures" / "eth.pcap").exists()
    assert "not standards-compliant" in (w / "README.md").read_text()


def test_ping_and_pcap_parsers(tmp_path):
    assert eth_port.parse_ping("20 packets transmitted, 19 received, 5% packet loss") == (20, 19)
    assert eth_port.pcap_echo_replies(b"\x0a\x0d\x0d\x0a" + bytes(40)) is None    # pcapng: not parsed


def test_eth_port_serve_answers_echo():
    from pemu import eth
    req = eth.icmp_echo_request(b"\x02\x00\x00\x00\x00\x01", eth.DEFAULT_MAC, (192, 168, 7, 1),
                                eth.DEFAULT_IP)

    class Chip:
        def __init__(self):
            self.rx, self.sent = [eth.with_fcs(req), eth.with_fcs(req)[:-1] + b"\x00"], []

        def eth_recv(self):
            return self.rx.pop(0) if self.rx else None

        def eth_send(self, f):
            self.sent.append(f)
    c = Chip()
    got = eth_port.serve(c, 0.05, lambda m: None)
    assert got == {"frames": 2, "fcs_bad": 1, "arp": 0, "echo_requests": 1, "replies": 1}
    assert c.sent and eth_port.pcap_echo_replies.__doc__


def test_capture_without_sigrok_is_noted_not_fatal(link, tmp_path, monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda name: None)
    tap_chain(link, [0x3BA00477])
    (tmp_path / "run.sr").write_bytes(b"x")
    out = io.StringIO()
    rc = jtag_target.main(["--khz", "3125", "--seed", "1", "--capture", str(tmp_path / "run.sr"),
                           "--capture-P", "jtag:tck=D0", "--out", str(tmp_path / "w")], link=link, out=out)
    assert rc == 0 and "not attached" in out.getvalue()
