"""pico_eth's PIO programs (pico/eth_pico/ethserdes.pio, run by sw/pemu/piosim.py)
against each other and against Chronium's eth_tx / eth_rx on pins 12 / 9."""

import os
import tempfile

from pemu import eth, eth_pico, piosim


def test_pico_eth_loopback():
    """Two simulated XIAOs exchange ARP and ICMP: the PIO model decodes
    pico_eth's own frames (a check of the model, not of Chronium)."""
    a = piosim.XiaoEth(b"\x02AAAAA", (192, 168, 7, 10), boot_garp=False, ppm=50)
    b = piosim.XiaoEth(b"\x02BBBBB", (192, 168, 7, 11), boot_garp=False, phase_ns=3.1)
    a.txq.append((100, eth.arp_request(a.mac, a.ip, b.ip)))
    t = 0.0
    while t < 250e3:
        t += 20
        a.run_to(t, b.tx_at)
        b.run_to(t, a.tx_at)
    assert [(len(d), ok) for _, d, ok in b.frames] == [(64, True)]
    assert [(len(d), ok) for _, d, ok in a.frames] == [(64, True)]
    assert a.frames[0][1][20:22] == b"\x00\x02"          # an ARP reply


def test_chronium_pings_pico_eth():
    out = tempfile.mkdtemp(prefix="eth_pico-")
    rc = eth_pico.main(["sim", out, "--count", "2", "--ppm", "-100", "--jitter", "2"])
    assert rc == 0
    assert os.path.exists(os.path.join(out, "eth_pico.pcap"))


def test_board_path_on_model():
    """`eth_pico board` through the real board driver (pemu_board over a
    link), with the chip model behind the link and the XIAO model on its pins."""
    from pemu.model import Core, is_port
    from pemu.periph import resolve

    class XiaoLink:
        def __init__(self):
            self.core = Core()
            self.x = piosim.XiaoEth(eth_pico.XIAO_MAC, eth_pico.XIAO_IP, ppm=-30, phase_ns=6.0)
            self.w = eth_pico.XiaoWires(self.x)

        def transfer(self, data):
            cmd, payload = data[0], data[1:]
            addr, rd = cmd & 0x7F, cmd & 0x80
            rx = bytearray(1)
            for i in range(0, len(payload), 2):
                if rd:
                    self._clock(pre=True, addr=addr)
                    w = self._clock(re=True, addr=addr)
                    self._clock(rc=True, addr=addr)
                    rx += bytes((w >> 8, w & 0xFF))
                else:
                    self._clock(we=True, addr=addr, wdata=payload[i] << 8 | payload[i + 1])
                if not is_port(addr, self.core.bank, self.core.n):
                    addr = (addr + 1) & 0x7F
            for _ in range(300):
                self._clock()
            return rx

        def _clock(self, **kw):
            c = self.core
            wires, uio, _ = resolve(c.pin_out, c.pin_oe, 0, 0)
            early, _, _ = resolve(c.pad_early(), c.pin_oe, 0, 0)
            ui = 0xFF & ~(1 << (eth_pico.RX_PIN - 8)) | self.w.step(wires) << (eth_pico.RX_PIN - 8)
            self.w.step2(early, wires)
            return c.clock(ui_in=ui, uio_in=uio, **kw)

    out = tempfile.mkdtemp(prefix="eth_pico-board-")
    link = XiaoLink()
    assert eth_pico.main(["board", out, "--count", "2", "--timeout-us", "5000000"], link=link) == 0
    assert link.x.diag["rx_badcrc"] == 0
