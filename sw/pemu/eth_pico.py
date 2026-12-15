"""Chronium pings a XIAO RP2040 that runs an independent 10BASE-T + lwIP stack.

The XIAO runs holysnippet/pico_eth (PIO 10BASE-T, BSD-3-Clause) with the
Pico SDK's lwIP, built from pinned source by .github/workflows/eth-pico.yaml
(pico/eth_pico/). It is 192.168.7.3. Chronium is 192.168.7.2.

Wiring (logic level, DC-coupled, no magnetics; ground through the USB cables):

    Chronium pin 12 (uo_out[4], Pmod JB7)  ->  XIAO D3 = GP29  (pico_eth RX)
    XIAO D9 = GP4 (pico_eth TX-, inverted) ->  Chronium pin 9 (ui_in[1], Pmod JC1)
    Chronium pin 7 (JA10) - XIAO D10 = GP3 : not used; GP3 stays an input

What happens: Chronium's eth_tx (engine 0, pin 12) sends an ARP request and
ICMP echo requests; its eth_rx (engine 1, pin 9) receives the replies. The
host (this script, over the board's USB serial link) builds the request
frames and the FCS, reads the received frames and checks their FCS. The
replies are built by lwIP on the XIAO; nothing on the Chronium side
answers anything.

    cd sw && python3 -m pemu.eth_pico sim OUTDIR [--ppm 10] [--jitter 2]
    cd sw && python3 -m pemu.eth_pico board OUTDIR [--port /dev/cu.usbserial-XXX]

Both write OUTDIR/eth_pico.pcap (frames with FCS, as Chronium sent and
received them), summary.json and, if tshark is installed, tshark.txt.
"""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import time

from . import eth
from .ethhost import RX_BASE, RX_WORDS, Station
from .ethping_sim import split_frames, write_pcap
from .host import EngineConfig
from .periph import bit

TX_PIN = 12              # uo_out[4], JB7: always driven (no output enable on uo_out)
RX_PIN = 9               # ui_in[1], JC1
CHIP_MAC = eth.DEFAULT_MAC
CHIP_IP = eth.DEFAULT_IP                     # 192.168.7.2
XIAO_MAC = bytes.fromhex("02584941 4f01".replace(" ", ""))   # 02:58:49:41:4f:01 ("XIAO")
XIAO_IP = (192, 168, 7, 3)
NS = 20.0                # one chip clock at 50 MHz


def tx_cfg():
    """eth_tx on one single-ended pin. No PINCFG.DIFF (pin 13 is left
    alone). Side-set still writes pin 12's direction, but uo_out pins are
    always driven, so the line idles at the level of the last write: high
    after TP_IDL. Link pulses therefore do not appear on pin 12 (they are
    high pulses on a line that is already high); pico_eth does not need
    them (it has no link-pulse detection)."""
    return EngineConfig(out_base=TX_PIN, set_base=TX_PIN, side_base=TX_PIN, out_count=1,
                        set_count=1, diff=False, out_right=True, autopull=True,
                        timeout=0xFFFF, crc_init=11, y=11)


def make_station(bench):
    st = Station(bench, rd_pin=RX_PIN)
    st.tx_cfg = tx_cfg()
    return st


async def read_frames(b, st, stats=None):
    """Every whole frame in the receive buffer (eth_rx may have put more
    than one there before the host looked), or [] if none.

    If the 64-word buffer filled up (two frames before the host looked),
    the rest of the last frame is still in engine 1's FIFO and would land
    at the start of the next buffer, so both engines are set up again."""
    if not (await b.flags()) & 2:
        return []
    end, left = await b.dma_state(1)
    words = await b.ram_read(RX_BASE, (end - RX_BASE) % 128 or RX_WORDS)
    if left == 0:
        if stats is not None:
            stats["rx_buffer_full"] = stats.get("rx_buffer_full", 0) + 1
        await st.start()
    else:
        await b.flag_clr(2)
        await b.dma(1, RX_BASE, RX_WORDS, rx=True)
    fs = split_frames(words, st.x)
    return fs or [eth.rx_decode(words, st.x)[0]]


class Log:
    def __init__(self, clock):
        self.clock = clock               # () -> ns
        self.rows = []                   # (t_ns, direction, label, bytes incl FCS)

    def add(self, direction, label, data):
        self.rows.append((self.clock(), direction, label, bytes(data)))


async def ping_xiao(b, st, wait_us, log, count=4, timeout_us=200_000, arp_tries=3):
    """ARP for the XIAO, then `count` pings. Returns a result dict."""
    res = {"arp_tries": 0, "xiao_mac": None, "pings": [], "rx_bad_fcs": 0, "rx_other": [],
           "answered_arp_for_chip": 0}

    async def drain():
        for f in await read_frames(b, st, res):
            log.add("xiao->chronium", "", f)
            res["rx_other"].append(f[12:14].hex())
            if not eth.fcs_ok(f):
                res["rx_bad_fcs"] += 1

    async def send(label, frame):
        await drain()                 # one frame per buffer: read what came unasked first
        await st.send(frame)
        log.add("chronium->xiao", label, eth.with_fcs(frame))

    async def collect(want, label):
        t_end = log.clock() + timeout_us * 1e3
        while log.clock() < t_end:
            await wait_us(200)
            for f in await read_frames(b, st, res):
                ok = eth.fcs_ok(f)
                log.add("xiao->chronium", "", f)
                if not ok:
                    res["rx_bad_fcs"] += 1
                    continue
                body = f[:-4]
                r = eth.respond(body, CHIP_MAC, CHIP_IP)
                if r is not None and body[12:14] == b"\x08\x06":
                    # lwIP may ask who 192.168.7.2 is: the host answers (not Chronium)
                    await send("ARP reply (host)", r)
                    res["answered_arp_for_chip"] += 1
                    continue
                got = want(body)
                if got is not None:
                    return got
                res["rx_other"].append(body[12:14].hex())
        return None

    def arp_reply(f):
        if f[12:14] == b"\x08\x06" and f[20:22] == b"\x00\x02" and f[28:32] == bytes(XIAO_IP):
            return f[22:28]
        return None

    for i in range(arp_tries):
        res["arp_tries"] = i + 1
        await send(f"ARP who-has {'.'.join(map(str, XIAO_IP))}",
                   eth.arp_request(CHIP_MAC, CHIP_IP, XIAO_IP))
        mac = await collect(arp_reply, "ARP")
        if mac:
            res["xiao_mac"] = mac.hex(":")
            break
    if not res["xiao_mac"]:
        return res
    mac = bytes.fromhex(res["xiao_mac"].replace(":", ""))
    ident = 0x4348                                   # "CH"
    for seq in range(1, count + 1):
        data = b"chronium" + bytes(range(48))        # 56 bytes, as ping's default
        t0 = log.clock()
        await send(f"ICMP echo request seq {seq}",
                   eth.icmp_echo_request(CHIP_MAC, mac, CHIP_IP, XIAO_IP, ident, seq, data))

        def echo(f, seq=seq, data=data):
            p = eth.parse_icmp_echo(f)
            if p and p[0] == 0 and p[1] == ident and p[2] == seq and bytes(p[3]) == data \
                    and f[26:30] == bytes(XIAO_IP):
                return True
            return None
        ok = await collect(echo, "echo")
        res["pings"].append({"seq": seq, "answered": bool(ok),
                             "host_seen_after_ms": round((log.clock() - t0) / 1e6, 3) if ok else None})
    return res


def tshark(pcap, out_txt):
    exe = shutil.which("tshark")
    if not exe:
        return None
    cmd = [exe, "-r", pcap, "-o", "eth.check_fcs:TRUE", "-o", "ip.check_checksum:TRUE",
           "-T", "fields", "-E", "header=y", "-e", "frame.number", "-e", "eth.src", "-e", "eth.dst",
           "-e", "eth.fcs.status", "-e", "ip.checksum.status", "-e", "icmp.checksum.status",
           "-e", "_ws.col.Protocol", "-e", "_ws.col.Info"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    with open(out_txt, "w") as fh:
        fh.write(p.stdout + p.stderr)
    return p.stdout


def finish(out, log, res, extra):
    os.makedirs(out, exist_ok=True)
    pcap = os.path.join(out, "eth_pico.pcap")
    write_pcap(pcap, log.rows)
    res = dict(res, **extra)
    res["frames"] = [{"t_ms": round(t / 1e6, 4), "dir": d, "label": lbl, "bytes": len(f),
                      "fcs_ok": eth.fcs_ok(f)} for t, d, lbl, f in log.rows]
    ts = tshark(pcap, os.path.join(out, "tshark.txt"))
    res["tshark"] = "tshark.txt" if ts is not None else "tshark not installed"
    answered = sum(p["answered"] for p in res["pings"])
    res["go"] = bool(res["xiao_mac"]) and answered == len(res["pings"]) > 0 and res["rx_bad_fcs"] == 0
    with open(os.path.join(out, "summary.json"), "w") as fh:
        json.dump(res, fh, indent=1, default=str)
    print(f"ARP: {'reply from ' + res['xiao_mac'] if res['xiao_mac'] else 'no reply'} "
          f"after {res['arp_tries']} request(s)")
    print(f"ping: {answered}/{len(res['pings'])} answered; frames with a bad FCS: {res['rx_bad_fcs']}")
    if ts:
        print(ts)
    print("GO" if res["go"] else "NO-GO")
    return 0 if res["go"] else 1


# ----- simulation: Chronium's Python model + the PIO model of pico_eth -----

class XiaoWires:
    """Connects piosim.XiaoEth to the chip model: a half-clock monitor of
    pin 12 (so the XIAO sees Chronium's late edges at 10 ns resolution) and
    the source of ui_in[1] (pin 9)."""

    half_clock = True

    def __init__(self, xiao, jitter_ns=0.0, seed=2):
        import random
        self.x = xiao
        self.k = 0
        self.prev = (1, 1)
        self.cur = (1, 1)
        self.jitter = jitter_ns
        self.rng = random.Random(seed)

    def _level(self, t):
        t0 = self.k * NS
        if t >= t0 + NS / 2:
            return self.cur[1]
        if t >= t0:
            return self.cur[0]
        if t >= t0 - NS / 2:
            return self.prev[1]
        return self.prev[0]

    def step2(self, early, wires):
        self.prev, self.cur = self.cur, (bit(early, TX_PIN), bit(wires, TX_PIN))
        self.x.run_to((self.k + 1) * NS, self._level)
        self.k += 1

    def step(self, wires):                  # as the ui_in[1] source
        t = self.k * NS + (self.rng.uniform(-self.jitter, self.jitter) if self.jitter else 0.0)
        return self.x.tx_at(t)


async def sim_async(a):
    from .bench import ModelBench
    from .piosim import XiaoEth
    b = ModelBench()
    xiao = XiaoEth(XIAO_MAC, XIAO_IP, ppm=a.ppm, phase_ns=a.phase, jitter_ns=a.jitter,
                   seed=a.seed, lwip_us=a.lwip_us)
    w = XiaoWires(xiao, jitter_ns=a.jitter, seed=a.seed + 1)
    b.monitor(w)
    b.ui(w, RX_PIN - 8)
    st = make_station(b)
    await st.start()
    log = Log(lambda: b.cycles * NS)

    async def wait_us(us):
        await b.run(int(us * 1e3 / NS))
    await wait_us(a.settle_us)              # the XIAO's boot gratuitous ARP arrives here
    res = await ping_xiao(b, st, wait_us, log, count=a.count, timeout_us=a.timeout_us)
    xi = [{"t_ms": round(t / 1e6, 4), "bytes": len(d), "fcs_ok": ok} for t, d, ok in xiao.frames]
    return finish(a.out, log, res, {"mode": "sim", "settings": vars(a), "xiao_diag": xiao.diag,
                                    "xiao_received": xi,
                                    "xiao_sent": [(round(t / 1e6, 4), len(f)) for t, f in xiao.sent],
                                    "sim_ms": b.cycles * NS / 1e6})


# ----- the board: Basys 3 over its USB serial link -----

async def board_async(a, link=None):
    from . import fpga
    from .hostapi import HostApi
    import pemu_board
    if link is None:
        link = fpga.SerialLink(a.port)
        warning = fpga.clock_warning(link.clock_hz())
        if warning:
            print("warning:", warning)
        link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    b = fpga._Bench(chip)
    for name in ("flags", "dma_state", "dma_wide", "flag_set", "flag_clr", "ram_read", "dma"):
        setattr(b, name, getattr(HostApi, name).__get__(b))
    st = make_station(b)
    await st.start()
    t0 = time.monotonic_ns()
    log = Log(lambda: time.monotonic_ns() - t0)

    async def wait_us(us):
        time.sleep(us / 1e6)
    try:
        res = await ping_xiao(b, st, wait_us, log, count=a.count, timeout_us=a.timeout_us)
    finally:
        await b.write(0x60, 0)               # stop both engines
        if hasattr(link, "close"):
            link.close()
    return finish(a.out, log, res, {"mode": "board", "settings": vars(a)})


def main(argv=None, link=None):
    p = argparse.ArgumentParser(prog="python3 -m pemu.eth_pico", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="mode", required=True)
    s = sub.add_parser("sim", help="Chronium model + PIO model of pico_eth (lwIP replies modelled)")
    s.add_argument("out")
    s.add_argument("--ppm", type=float, default=10.0, help="XIAO clock error vs Chronium")
    s.add_argument("--phase", type=float, default=3.7, help="XIAO clock phase, ns")
    s.add_argument("--jitter", type=float, default=2.0, help="sampling jitter both ways, +- ns")
    s.add_argument("--lwip-us", type=float, default=40.0, help="XIAO time from frame end to reply")
    s.add_argument("--settle-us", type=float, default=300.0)
    s.add_argument("--count", type=int, default=3)
    s.add_argument("--timeout-us", type=float, default=2000.0)
    s.add_argument("--seed", type=int, default=1)
    r = sub.add_parser("board", help="the Basys 3 and the XIAO on the bench")
    r.add_argument("out")
    r.add_argument("--port", default=os.environ.get("PEMU_PORT"), help="Basys 3 serial port")
    r.add_argument("--count", type=int, default=10)
    r.add_argument("--timeout-us", type=float, default=1_000_000)
    a = p.parse_args(argv)
    return asyncio.run(sim_async(a) if a.mode == "sim" else board_async(a, link))


if __name__ == "__main__":
    raise SystemExit(main())
