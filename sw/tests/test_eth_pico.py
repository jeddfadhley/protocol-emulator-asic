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
