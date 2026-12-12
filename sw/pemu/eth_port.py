"""10BASE-T through a MagJack into a real computer's Ethernet port: Chronium
answers ARP and ping; the computer's own ping and packet capture are the
record.

    cd sw
    python3 -m pemu.eth_port --seconds 60 --peer-os "macOS 14.5" \\
        --peer-nic "Apple USB 10/100 adapter" --ping-log ping.txt --pcap eth.pcap

Wiring: docs/fpga.md section 8 (JXADC: TD+/TD- from JXADC2/JXADC8 through
33 Ohm, RD+/RD- into the differential input JXADC1/JXADC7 with the
termination, bias and idle offset shown there). On the computer: set the
port to 10 Mbit/s half duplex if it lets you (macOS: System Settings,
Network, the adapter, Details, Hardware, Configure manually), give it
192.168.7.1/24, start `sudo tcpdump -i <if> -w eth.pcap` (classic pcap;
Wireshark: save as "pcap"), then `ping -c 20 192.168.7.2 > ping.txt`.

Chronium runs eth_rx/eth_tx (the `pemu.fpga eth-serve` path: the host
answers each frame through Chronium). This tool logs every frame it sees
and every reply, then reads the computer's ping output and capture:
GO = ping reports N/N received (0 % loss), the capture holds N ICMP echo
replies from 192.168.7.2, and Chronium answered every echo request it
received with a good FCS. The capture and the ping text are copied into the
witness with their SHA-256.

Honest wording: "a real computer's Ethernet port"; transmit amplitude about
+-1.5 V with 33 Ohm (measure it and give --amplitude-v), under the 2.2-2.8 V
of IEEE 802.3 clause 14: not "standards-compliant". The receive side uses
the FPGA's LVDS_25 differential input with an external bias, not a 10BASE-T
receiver. Half duplex only, 10 Mbit/s only.
"""

import argparse
import os
import re
import struct
import sys
import time

from . import devbus, eth

CHRONIUM_IP = (192, 168, 7, 2)


def parse_ping(text):
    """BSD/Linux ping summary -> (transmitted, received) or None."""
    m = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def pcap_echo_replies(data, ip=CHRONIUM_IP):
    """Classic pcap (Ethernet link type) -> number of ICMP echo replies from
    `ip`, and the frame count; None if the file is not classic pcap."""
    if len(data) < 24:
        return None
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        en = "<"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        en = ">"
    else:
        return None
    if struct.unpack(en + "I", data[20:24])[0] != 1:
        return None
    i, frames, replies = 24, 0, 0
    while i + 16 <= len(data):
        incl = struct.unpack(en + "I", data[i + 8:i + 12])[0]
        f = data[i + 16:i + 16 + incl]
        i += 16 + incl
        frames += 1
        if len(f) >= 35 and f[12:14] == b"\x08\x00" and f[23] == 1 and tuple(f[26:30]) == tuple(ip) \
                and f[34] == 0:
            replies += 1
    return replies, frames


def serve(chip, seconds, log, ip=CHRONIUM_IP):
    """Answer ARP/ping for `seconds`; returns counts."""
    from .eth import DEFAULT_MAC
    c = {"frames": 0, "fcs_bad": 0, "arp": 0, "echo_requests": 0, "replies": 0}
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        f = chip.eth_recv()
        if f is None:
            continue
        c["frames"] += 1
        if not eth.fcs_ok(f):
            c["fcs_bad"] += 1
            continue
        body = f[:-4]
        kind = "ARP" if body[12:14] == b"\x08\x06" else "IPv4"
        echo = kind == "IPv4" and len(body) > 34 and body[23] == 1 and body[34] == 8 \
            and tuple(body[30:34]) == tuple(ip)
        c["arp"] += kind == "ARP"
        c["echo_requests"] += echo
        reply = eth.respond(body, DEFAULT_MAC, ip)
        if reply:
            chip.eth_send(reply)
            c["replies"] += 1
        log(f"rx {len(f):4d} bytes {kind}{' echo request' if echo else ''} -> "
            f"{'reply' if reply else 'ignored'}")
    return c


def run(link, out, argv=None, seconds=60.0, ping_log=None, pcap=None, peer_os=None, peer_nic=None,
        amplitude=None, link_led=None, out_dir=None, bitstream=None, serve_fn=None, notes=()):
    ev = devbus.Evidence("eth_port", out, argv, out_dir, bitstream,
                         "Chronium 10BASE-T through a MagJack into a real computer's Ethernet port",
                         f"the computer: {peer_os or '?'}, NIC {peer_nic or '?'}; its ping and packet capture")
    ev.data["peer"] = {"os": peer_os, "nic": peer_nic, "link_led": link_led,
                       "amplitude_v_measured": amplitude, "written_by_us": False,
                       "firmware": "the computer's own network stack, ping and tcpdump/Wireshark"}
    ev.notes += ["Real computer's port through a MagJack; transmit about +-1.5 V with 33 Ohm (IEEE 802.3 "
                 "clause 14 asks 2.2-2.8 V): not standards-compliant. Receive through the FPGA's LVDS_25 "
                 "input with external bias (docs/fpga.md section 8). 10 Mbit/s half duplex only."]
    ev.notes += list(notes)
    chip = devbus.open_chip(link)
    ev.board(link, chip)
    import pemu_board
    p = pemu_board.Pemu(link)
    p.eth_start()
    ev.log(f"Chronium is 192.168.7.2 (MAC 02:50:45:4d:55:01); serving {seconds:g} s. "
           "On the computer: ping -c N 192.168.7.2 now.")
    c = (serve_fn or serve)(p, seconds, ev.log)
    res = dict(c)
    res["unanswered_echo"] = c["echo_requests"] - min(c["echo_requests"], c["replies"] - c["arp"])
    for name, path in (("ping", ping_log), ("pcap", pcap)):
        if path and os.path.exists(path):
            ev.data.setdefault("peer_files", {})[name] = {"file": os.path.basename(path),
                                                          "sha256": devbus.sha256_file(path)}
    if ping_log and os.path.exists(ping_log):
        text = open(ping_log, errors="replace").read()
        ev.texts.append(("logs/peer-ping.txt", text))
        pr = parse_ping(text)
        res["ping_sent"], res["ping_received"] = pr if pr else (None, None)
    if pcap and os.path.exists(pcap):
        data = open(pcap, "rb").read()
        ev.files.append((pcap, "captures/" + os.path.basename(pcap)))
        r = pcap_echo_replies(data)
        res["pcap_echo_replies"], res["pcap_frames"] = r if r else (None, None)
        res["pcap_classic"] = r is not None
    ev.log(f"frames {c['frames']} ({c['fcs_bad']} bad FCS), ARP {c['arp']}, echo requests "
           f"{c['echo_requests']}, replies sent {c['replies']}; ping {res.get('ping_received')}/"
           f"{res.get('ping_sent')}; capture: {res.get('pcap_echo_replies')} echo replies from 192.168.7.2")
    n = res.get("ping_sent")
    res["go"] = bool(n) and res.get("ping_received") == n and res.get("pcap_echo_replies") is not None \
        and res["pcap_echo_replies"] >= n and res["unanswered_echo"] == 0
    ev.log(("GO" if res["go"] else "NO-GO") + ": ping through a real Ethernet port")
    ev.limit("ping replies lost (the computer's own count)", 0, 0, "", "the GO rule (docs/board-txrx.md)",
             ["result", "ping_lost"])
    res["ping_lost"] = (n - res["ping_received"]) if n is not None and res.get("ping_received") is not None else None
    ev.limit("echo requests Chronium saw but did not answer", 0, 0, "", "the GO rule",
             ["result", "unanswered_echo"])
    if amplitude is not None:
        ev.limit("transmit amplitude, measured (shown)", None, None, "V",
                 "IEEE 802.3 clause 14: 2.2-2.8 V peak differential; this design gives about 1.5 V",
                 ["peer", "amplitude_v_measured"])
    ev.save(result=res)
    return 0 if res["go"] else 1


def main(argv=None, link=None, out=None, serve_fn=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.eth_port", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--seconds", type=float, default=60, help="how long Chronium answers (default 60)")
    p.add_argument("--ping-log", help="the computer's `ping -c N 192.168.7.2` output, saved to a file")
    p.add_argument("--pcap", help="the computer's capture (classic pcap: tcpdump -w, or Wireshark 'pcap')")
    p.add_argument("--peer-os", help="the computer's OS and version")
    p.add_argument("--peer-nic", help="the Ethernet port or adapter (model)")
    p.add_argument("--amplitude-v", type=float, help="measured TX amplitude, peak differential (V)")
    p.add_argument("--link-led", choices=("on", "off", "blinking"), help="the computer's link LED")
    p.add_argument("--note", action="append", default=[])
    a = p.parse_args(argv)
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a.seconds, a.ping_log, a.pcap,
               a.peer_os, a.peer_nic, a.amplitude_v, a.link_led, a.out, a.bit, serve_fn, a.note)


if __name__ == "__main__":
    sys.exit(main())
