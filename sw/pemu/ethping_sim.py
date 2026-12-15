"""`ping` from a laptop through a USB Ethernet adapter, in simulation.

A model of the laptop's adapter (a 10BASE-T PHY plus a macOS-like network
stack) is wired to Chronium's Ethernet pins through the Python model:

- Its transmitter drives the receive comparator input (ui_in[0]) with real
  10BASE-T line coding from its own clock (`--ppm`, phase, edge jitter):
  fast link pulses at link-up, normal link pulses every 16 ms, then the
  traffic a Mac sends on a manually configured port (gratuitous ARP,
  IPv6 neighbour solicitation and MLD report, a 300-byte mDNS frame), an
  ARP request for 192.168.7.2 and pings with a macOS payload.
- Its receiver watches TD+/TD- every 10 ns and decodes them with its own
  digital PLL (written here; it does not use EthMonitor). It checks the
  link pulses (width, spacing) before it calls the link up, as a PHY does.
- The host is ethhost.Station's logic, but slow: it polls the chip every
  `--poll-us` and takes `--host-us` from seeing a frame to reading it
  (the FTDI path on the Basys 3 takes ~50-80 ms; the default here is
  compressed so the run finishes in a few minutes).
- Time between pings is compressed too (`--gap-ms`); link pulses and every
  wire-level time are real.

Both directions are written to a pcap file (nanosecond timestamps, frames
with FCS) for Wireshark/tshark, together with a JSON summary.

    cd sw && python3 -m pemu.ethping_sim OUTDIR [--ppm 100] [--jitter 3]
"""

import argparse
import json
import os
import random
import struct
import time

from . import eth
from .bench import ModelBench
from .ethhost import Station
from .periph import bit
from .scenarios import ETH_RD, ETH_TD

NS = 20.0                                   # one chip clock at 50 MHz
MAC = b"\xa0\xce\xc8\x12\x34\x56"           # the adapter (an OUI of a USB adapter maker)
IP = (192, 168, 7, 1)
CHIP_IP = eth.DEFAULT_IP
V6_LL = bytes.fromhex("fe80000000000000a2cec8fffe123456")


# ----- frames a Mac sends -----

def _icmpv6(src, dst, body, hop=255):
    pseudo = src + dst + struct.pack(">IxxxB", len(body), 58)
    c = eth._csum(pseudo + body)
    body = body[:2] + struct.pack(">H", c) + body[4:]
    ip6 = struct.pack(">IHBB", 0x60000000, len(body), 58, hop) + src + dst
    return ip6 + body


def mac_chatter():
    """What macOS sends after link-up on a static-IPv4 port (shapes only)."""
    garp = eth.ethernet(eth.BROADCAST, MAC, eth.ETH_ARP,
                        b"\x00\x01\x08\x00\x06\x04\x00\x01" + MAC + bytes(IP) + bytes(6) + bytes(IP))
    tgt = V6_LL
    sol = bytes.fromhex("ff0200000000000000000001ff") + tgt[-3:]
    ns = _icmpv6(bytes(16), sol, b"\x87\x00\x00\x00" + bytes(4) + tgt)
    ns = eth.ethernet(b"\x33\x33\xff" + tgt[-3:], MAC, 0x86DD, ns)
    mld_dst = bytes.fromhex("ff020000000000000000000000000016")
    rec = b"\x04\x00\x00\x00" + sol
    mld = _icmpv6(V6_LL, mld_dst, b"\x8f\x00\x00\x00\x00\x00\x00\x01" + rec, hop=1)
    mld = eth.ethernet(b"\x33\x33\x00\x00\x00\x16", MAC, 0x86DD, mld)
    mdns = eth.udp_frame(bytes(range(256)) + bytes(44), src_mac=MAC,
                         dst_mac=b"\x01\x00\x5e\x00\x00\xfb", src_ip=IP,
                         dst_ip=(224, 0, 0, 251), sport=5353, dport=5353)
    return [("gratuitous ARP", garp), ("IPv6 NS (DAD)", ns), ("MLDv2 report", mld),
            ("mDNS, 342 bytes", mdns)]


def arp_request():
    return eth.arp_request(MAC, IP, CHIP_IP)


def ping(chip_mac, ident, seq, t_us):
    data = struct.pack(">II", int(t_us // 1_000_000), int(t_us % 1_000_000)) + bytes(range(8, 56))
    msg = bytearray([8, 0, 0, 0, ident >> 8, ident & 255, seq >> 8, seq & 255]) + data
    c = eth._csum(bytes(msg))
    msg[2:4] = struct.pack(">H", c)
    return eth.ethernet(chip_mac, MAC, eth.ETH_IPV4,
                        eth.ipv4(IP, CHIP_IP, 1, bytes(msg), ident=0x4000 + seq))


# ----- the adapter's transmitter -----

class PeerTx:
    """Drives ui_in[0] (the comparator output) from the adapter's own clock.

    Times are chip time in ns. `ppm` stretches every duration the adapter
    makes; every edge also moves by up to +-jitter ns. Idle is 0 (the
    comparator's offset holds it low); a frame ends with TP_IDL (high
    300 ns); link pulses are 100 ns high. `ring_ns` adds a short glitch
    after TP_IDL, as a comparator might give while the line settles.
    """

    def __init__(self, ppm=0.0, jitter_ns=0.0, ring_ns=0.0, seed=1):
        self.k = 1 + ppm * 1e-6
        self.jitter = jitter_ns
        self.ring = ring_ns
        self.rng = random.Random(seed)
        self.edges = []          # (t_ns, level), appended in time order
        self.i = 0
        self.level = 0
        self.t = 0.0
        self.busy_until = 0.0

    def _edge(self, t, v):
        j = self.rng.uniform(-self.jitter, self.jitter) if self.jitter else 0.0
        self.edges.append((t + j, v))

    def pulse(self, t, width=100.0):
        self._edge(t, 1)
        self._edge(t + width * self.k, 0)
        self.busy_until = max(self.busy_until, t + width * self.k)

    def flp_burst(self, t, word=0x05E1):
        """A fast link pulse burst: 17 clock pulses 125 us apart, a data
        pulse between them for each 1 bit (10/100, half/full, 802.3)."""
        for i in range(17):
            self.pulse(t + i * 125_000 * self.k)
            if i < 16 and (word >> i) & 1:
                self.pulse(t + (i * 125_000 + 62_500) * self.k)
        return t + 16 * 125_000 * self.k + 100

    def frame(self, t, data):
        """Send preamble, SFD and `data` (with FCS) from time t; returns the end."""
        half = 50.0 * self.k
        level = 0
        for h in eth.manchester(eth.bits_lsb_first(eth.PREAMBLE + bytes(data))):
            if h != level:
                self._edge(t, h)
                level = h
            t += half
        if level != 1:
            self._edge(t, 1)
        t += 6 * half                                  # TP_IDL
        self._edge(t, 0)
        if self.ring:
            self._edge(t + 60, 1)
            self._edge(t + 60 + self.ring, 0)
        self.busy_until = t + 100
        return t

    def step(self, wires):
        self.t += NS
        while self.i < len(self.edges) and self.edges[self.i][0] <= self.t:
            self.level = self.edges[self.i][1]
            self.i += 1
        return self.level


# ----- the adapter's receiver -----

class PeerRx:
    """Watches TD+/TD- every 10 ns and decodes them like a 10BASE-T PHY:
    squelch on idle (both wires equal), a digital PLL on mid-bit
    transitions (window 70-130 ns after the last one), SFD = the first
    "1, 1". Link pulses are bursts that are a single positive run."""

    half_clock = True

    def __init__(self, on_frame):
        self.on_frame = on_frame
        self.u = 0
        self.cur, self.n = 0, 0
        self.runs = []
        self.start = 0
        self.nlps = []           # (start ns, width ns)
        self.frames = []         # (start ns, end ns, bytes incl FCS, preamble bits, tp_idl ns)
        self.bad = []
        self.active = False

    def _state(self, w):
        p, n = bit(w, ETH_TD), bit(w, ETH_TD + 1)
        return 0 if p == n else (1 if p else -1)

    def step2(self, first, second):
        self._unit(self._state(first))
        self._unit(self._state(second))
        return 0

    def _unit(self, s):
        if s == self.cur:
            self.n += 1
        else:
            if self.cur == 0:
                self.runs, self.start, self.active = [], self.u, True
            else:
                self.runs.append((self.cur, self.n))
                if s == 0:
                    self.active = False
                    self._burst()
            self.cur, self.n = s, 1
        self.u += 1

    def _burst(self):
        t0 = self.start * 10.0
        if len(self.runs) == 1 and self.runs[0][0] == 1:
            self.nlps.append((t0, self.runs[0][1] * 10.0))
            return
        trans, u, prev = [], 0, None
        for s, n in self.runs:
            if prev is not None:
                trans.append((u, s))
            u += n
            prev = s
        end_u = u
        if not trans:
            self.bad.append((t0, "burst with no transitions"))
            return
        bits = []
        t_last, s = trans[0]
        bits.append(1 if s == 1 else 0)
        k = 1
        while True:
            while k < len(trans) and trans[k][0] < t_last + 7:
                k += 1          # a bit-boundary transition, skipped
            if k < len(trans) and trans[k][0] <= t_last + 13:
                t_last, s = trans[k]
                bits.append(1 if s == 1 else 0)
                k += 1
            else:
                break
        tail = (end_u - t_last) * 10.0
        sfd = next((i for i in range(1, len(bits)) if bits[i - 1] == bits[i] == 1), None)
        if sfd is None:
            self.bad.append((t0, "no SFD"))
            return
        body = bits[sfd + 1:]
        if len(body) % 8:
            self.bad.append((t0, f"{len(body)} bits after the SFD"))
        data = bytes(sum(b << i for i, b in enumerate(body[j:j + 8]))
                     for j in range(0, len(body) - 7, 8))
        rec = (t0, (self.start + end_u) * 10.0, data, sfd + 1, tail)
        self.frames.append(rec)
        self.on_frame(rec)


# ----- the laptop -----

class Laptop:
    """Link-up, chatter, ARP, pings, with carrier sense (it defers while the
    chip transmits) and an ARP retry. Times in chip ns."""

    def __init__(self, tx, count=4, gap_ms=5.0, arp_retry_ms=8.0, chatter=True):
        self.tx = tx
        self.count = count
        self.gap = gap_ms * 1e6
        self.arp_retry = arp_retry_ms * 1e6
        self.chatter = chatter
        self.rx = None
        self.log = []                 # (t_ns, direction, label, bytes incl FCS)
        self.link_up = None
        self.chip_mac = None
        self.pending = []             # (t_ns, label, frame without FCS)
        self.next_nlp = 16e6
        self.state = "link"
        self.ident = 0x5A3C
        self.sent_pings = {}
        self.replies = {}
        self.arp_tries = 0
        self.collisions = 0
        self._coll = None
        self.t = 0.0
        self.deadline = None

    def start(self):
        self.tx.flp_burst(2_000)

    def on_frame(self, rec):
        t0, t1, data, _, _ = rec
        self.log.append((t0, "chip->laptop", "", data))
        f = data[:-4]
        if not eth.fcs_ok(data):
            return
        if len(f) >= 42 and f[12:14] == b"\x08\x06" and f[20:22] == b"\x00\x02" \
                and bytes(f[28:32]) == bytes(CHIP_IP) and self.chip_mac is None:
            self.chip_mac = f[22:28]
            self._pings(t1 + 1e6)
        p = eth.parse_icmp_echo(f)
        if p and p[0] == 0 and p[1] == self.ident and p[2] in self.sent_pings:
            self.replies[p[2]] = t1

    def _queue(self, t, label, frame):
        self.pending.append((t, label, frame))
        self.pending.sort(key=lambda x: x[0])

    def _arp(self, t):
        self.arp_tries += 1
        self._queue(t, f"ARP who-has (try {self.arp_tries})", arp_request())
        self.arp_due = t + self.arp_retry

    def _pings(self, t):
        for seq in range(self.count):
            self._queue(t + seq * self.gap, f"ping seq {seq}", None)
        self.deadline = t + self.count * self.gap + 4e6

    def tick(self, t_ns):
        """Called every few us of chip time."""
        self.t = t_ns
        rx = self.rx
        if self.link_up is None:
            ok = [a for a, w in rx.nlps if 80 <= w <= 120]
            gaps = [b - a for a, b in zip(ok, ok[1:])]
            if len(gaps) >= 2 and all(7e6 < g < 50e6 for g in gaps[-2:]):
                self.link_up = t_ns
                t = t_ns + 0.2e6
                if self.chatter:
                    # NS and MLD queued together: they go back to back (9.6 us gap)
                    for dt, (label, f) in zip((0, 0.4e6, 0.4e6, 1.2e6), mac_chatter()):
                        self._queue(t + dt, label, f)
                self._arp(t + 2e6)
        if self.chip_mac is None and self.arp_tries and t_ns > self.arp_due and self.arp_tries < 5:
            self._arp(t_ns)
        while self.pending and self.pending[0][0] <= t_ns:
            if rx.active or t_ns < self.tx.busy_until + 9_600:   # carrier sense + IFG
                break
            _, label, f = self.pending.pop(0)
            if f is None:
                seq = int(label.split()[-1])
                f = ping(self.chip_mac, self.ident, seq, t_ns / 1e3)
                self.sent_pings[seq] = t_ns
            fr = eth.with_fcs(f)
            end = self.tx.frame(t_ns + 200, fr)
            self.log.append((t_ns + 200, "laptop->chip", label, fr))
            self.next_nlp = end + 16e6
            break
        if t_ns >= self.next_nlp and not self.pending:
            if not rx.active:
                self.tx.pulse(t_ns)
            self.next_nlp = t_ns + 16e6
        # a collision: the chip transmits while we do (it has no carrier sense)
        if rx.active and self.tx.busy_until > t_ns and rx.start != self._coll:
            self._coll = rx.start
            self.collisions += 1


# ----- the slow host -----

def split_frames(words, x):
    """Every whole frame in an eth_rx buffer that holds several.

    eth_rx ends each frame with the partial word (pushed even when empty)
    and the word X_init - bits, and starts the next frame on a fresh word.
    So a frame of n bits is n // 16 + 2 words, and its last word says n.
    Walk forward, trying each frame length (60-124 bytes with FCS... whole
    bytes) and keep the one whose count word matches and whose FCS is good.
    """
    out, i = [], 0
    while i + 2 < len(words):
        for nbytes in range(64, 125):
            nbits = 8 * nbytes
            j = i + nbits // 16 + 1
            if j < len(words) and words[j] == (x - nbits) & 0xFFFF:
                f, _ = eth.rx_decode(words[i:j + 1], x)
                if eth.fcs_ok(f):
                    out.append(f)
                    i = j + 1
                    break
        else:
            break
    return out


async def _poll_split(b, st):
    """Like Station.poll, but returns every whole frame in the buffer."""
    from .ethhost import RX_BASE, RX_WORDS
    if not (await b.flags()) & 2:
        return []
    end, _ = await b.dma_state(1)
    words = await b.ram_read(RX_BASE, (end - RX_BASE) % 128 or RX_WORDS)
    await b.flag_clr(2)
    await b.dma(1, RX_BASE, RX_WORDS, rx=True)
    return split_frames(words, st.x) or [eth.rx_decode(words, st.x)[0]]


async def serve(b, st, lap, poll_us, host_us, limit_s, split=False):
    stats = {"frames_read": 0, "bad_fcs": 0, "replies": 0, "kinds": []}
    poll = int(poll_us * 1e3 / NS)
    lat = int(host_us * 1e3 / NS)
    step = 250                                  # laptop tick every 5 us
    t_wall = time.time()
    next_poll = 0
    while True:
        t_ns = b.cycles * NS
        lap.tick(t_ns)
        if lap.deadline and t_ns > lap.deadline:
            break
        if t_ns > 0.4e9 or time.time() - t_wall > limit_s:
            stats["stopped"] = "time limit"
            break
        if b.cycles >= next_poll:
            next_poll = b.cycles + poll
            if (await b.flags()) & 2:
                await _run_ticking(b, lap, lat, step)          # FTDI + Python
                end = (await b.dma_state(1))[0]
                fs = await _poll_split(b, st) if split else [await st.poll()]
                for f in fs:
                    if f is None:
                        continue
                    stats.setdefault("reads", []).append((round(b.cycles * NS / 1e6, 3), end, len(f), eth.fcs_ok(f)))
                    stats["frames_read"] += 1
                    if not eth.fcs_ok(f):
                        stats["bad_fcs"] += 1
                        stats["kinds"].append(("bad FCS", len(f)))
                        continue
                    reply = eth.respond(f[:-4], eth.DEFAULT_MAC, CHIP_IP)
                    stats["kinds"].append((_kind(f), len(f)))
                    if reply:
                        await st.send(reply)
                        stats["replies"] += 1
                continue
        await b.run(step)
    return stats


async def _run_ticking(b, lap, n, step):
    while n > 0:
        await b.run(min(step, n))
        n -= step
        lap.tick(b.cycles * NS)


def _kind(f):
    et = f[12] << 8 | f[13]
    return {0x0806: "ARP", 0x0800: "IPv4", 0x86DD: "IPv6"}.get(et, hex(et))


# ----- output -----

def write_pcap(path, log):
    with open(path, "wb") as fh:
        fh.write(struct.pack("<IHHiIII", 0xA1B23C4D, 2, 4, 0, 0, 65535, 1))
        for t, _, _, data in sorted(log, key=lambda x: x[0]):
            ns = int(t)
            fh.write(struct.pack("<IIII", ns // 10**9, ns % 10**9, len(data), len(data)))
            fh.write(data)


async def main_async(a):
    b = ModelBench()
    tx = PeerTx(ppm=a.ppm, jitter_ns=a.jitter, ring_ns=a.ring, seed=a.seed)
    lap = Laptop(tx, count=a.count, gap_ms=a.gap_ms, chatter=not a.no_chatter)
    rx = PeerRx(lap.on_frame)
    lap.rx = rx
    b.monitor(rx)
    st = Station(b)                     # real link-pulse timing: 12 x 65537 + 8 clocks
    b.cycles = 0
    # The adapter's clock phase relative to ours: start its first edge off-grid.
    tx.t = 0.0
    await st.start()
    b.ui(tx, ETH_RD - 8)
    lap.start()
    stats = await serve(b, st, lap, a.poll_us, a.host_us, a.limit_s, split=a.split)
    nl = [t for t, w in rx.nlps]
    out = {
        "settings": vars(a),
        "sim_ms": b.cycles * NS / 1e6,
        "chip_nlp_widths_ns": sorted({w for _, w in rx.nlps}),
        "chip_nlp_gaps_ms": sorted({round((y - x) / 1e6, 4) for x, y in zip(nl, nl[1:])
                                    if not any(x < f[0] < y for f in rx.frames)}),
        "link_up_ms": lap.link_up and lap.link_up / 1e6,
        "arp_tries": lap.arp_tries,
        "collisions": lap.collisions,
        "chip_mac": lap.chip_mac and lap.chip_mac.hex(":"),
        "pings_sent": len(lap.sent_pings),
        "pings_answered": len(lap.replies),
        "reply_after_request_ms": [round((lap.replies[s] - lap.sent_pings[s]) / 1e6, 3)
                                   for s in sorted(lap.replies)],
        "chip_frames": [{"t_ms": round(t0 / 1e6, 4), "bytes": len(d), "fcs_ok": eth.fcs_ok(d),
                         "preamble_sfd_bits": pb, "tp_idl_ns": tl}
                        for t0, _, d, pb, tl in rx.frames],
        "decoder_errors": rx.bad,
        "host": stats,
        "laptop_sent": [(round(t / 1e6, 4), lbl, len(d)) for t, dr, lbl, d in lap.log
                        if dr == "laptop->chip"],
    }
    os.makedirs(a.out, exist_ok=True)
    write_pcap(os.path.join(a.out, "ping.pcap"), lap.log)
    with open(os.path.join(a.out, "summary.json"), "w") as fh:
        json.dump(out, fh, indent=1, default=str)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("out")
    p.add_argument("--ppm", type=float, default=100.0, help="adapter clock error")
    p.add_argument("--jitter", type=float, default=3.0, help="edge jitter, +- ns")
    p.add_argument("--ring", type=float, default=0.0, help="glitch after TP_IDL, ns (0 = none)")
    p.add_argument("--count", type=int, default=4)
    p.add_argument("--gap-ms", type=float, default=5.0)
    p.add_argument("--poll-us", type=float, default=200.0)
    p.add_argument("--host-us", type=float, default=1000.0)
    p.add_argument("--no-chatter", action="store_true")
    p.add_argument("--split", action="store_true",
                   help="host reads every whole frame from the buffer (proposed fix)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--limit-s", type=float, default=1800.0, help="wall-clock limit")
    a = p.parse_args(argv)
    import asyncio
    out = asyncio.run(main_async(a))
    keys = ("sim_ms", "chip_nlp_widths_ns", "chip_nlp_gaps_ms", "link_up_ms", "arp_tries", "collisions",
            "pings_sent", "pings_answered", "reply_after_request_ms", "decoder_errors")
    for k in keys:
        print(f"{k}: {out[k]}")
    print("host:", out["host"])


if __name__ == "__main__":
    main()
