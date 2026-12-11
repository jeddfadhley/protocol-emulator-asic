"""CAN between Chronium and a real CAN controller.

    cd sw
    python3 -m pemu.can_peer tx --peer-serial /dev/cu.usbmodemXXXX      # Blue Pill bxCAN (default)
    python3 -m pemu.can_peer tx --rate 500000 --peer-log candump.log     # a Linux candump log
    python3 -m pemu.can_peer rx --peer-can gs_usb:0                      # the peer sends (python-can)

Peers: the default is an STM32F103 "Blue Pill" (its own bxCAN controller)
running the unmodified STM32_CAN example Read (500 kbit/s, frames printed
on USART1, read on the Mac through the XIAO's debugprobe UART bridge). The
alternative is a Raspberry Pi Pico with Klipper's USB-CAN bridge (can2040)
logged with Linux candump, or any gs_usb/slcan adapter through python-can.

tx: Chronium (sw/programs/can_tx.pasm) sends --frames seeded random
standard data frames. For each frame Chronium reports the ACK slot it saw
(the RXD level pushed at the end of the frame); the peer's own log
(the Blue Pill's Serial log, Linux `candump -L can0` or `-t z`, or
python-can live) must
list every frame once, in order, with the same ID and data. The frame's
CRC and bit stuffing are computed by the host (pemu.can.tx_words) and the
engine plays the bits; the ACK and arbitration monitoring are the engine's.

rx: the peer sends the frames (`cansend can0 ID#DATA`, one line each: the
tool writes them to a script and waits, or sends them itself with
--peer-can). Chronium (sw/programs/can_rx.pasm) decodes each frame, checks
its CRC and drives the ACK slot; its words go into the packet RAM by DMA.
A CAN sender repeats a frame until someone ACKs it, and Chronium is the
only other node, so each frame received exactly once means Chronium's ACK
was seen by the peer's controller.

Bus (--bus): `transceiver` (the default and the documented setup: two
SN65HVD230 3.3 V boards, CANH/CANL twisted, 120 Ohm at each end) or
`logic-level` (no transceivers: a wired-AND bus through two Schottky diodes
and a 4.7 kOhm pull-up; Siemens application note AP2921). The logic-level
bus is outside can2040's documented support (its docs require a
transceiver) and is labelled so in the witness.

Pins: TXD = JA7 (Chronium pin 4, push-pull; recessive = high), RXD = JC3
(input pin 11, pull-up). Rates: 1 Mbit/s, 500 and 250 kbit/s.

Exit status 0 = GO, 1 = NO-GO.
"""

import argparse
import os
import random
import re
import sys
import time

from . import can, devbus, peer
from .host import EngineConfig, ctrl, setup_writes
from .model import (A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_FLAG_CLR, A_FLAGS, A_PIN_OE, A_PIN_SET,
                    A_RAM_ADDR, A_RAM_DATA, R_FIFO, R_STATUS, engine_base)
from .scenarios import program

TXD, RXD = 4, 11                 # JA7, JC3
CAN_LOST = 1 << 2
RATES = {1_000_000: (1, 0), 500_000: (3, 1), 250_000: (7, 3)}   # rate: (can_tx, can_rx CLKDIV)
BUS_LABEL = {
    "transceiver": "through two SN65HVD230 transceivers (CANH/CANL, 120 Ohm at each end)",
    "logic-level": "logic-level wired-AND bench bus, no transceivers (Schottky diodes + 4.7 kOhm "
                   "pull-up, Siemens AP2921): off-spec; not supported by can2040 upstream, and "
                   "outside ISO 11898-2 for any controller",
}

CANDUMP = [re.compile(r"\)\s+\S+\s+([0-9A-Fa-f]{3,8})#(R|[0-9A-Fa-f]*)"),          # candump -L
           re.compile(r"\S+\s+([0-9A-Fa-f]{3,8})\s+\[(\d)\]\s*((?:[0-9A-Fa-f]{2}\s*)*)")]   # -t z


def parse_candump(text):
    """candump -L / -t z output -> [(ident, data)] (standard IDs only)."""
    out = []
    for ln in text.splitlines():
        m = CANDUMP[0].search(ln)
        if m:
            if m.group(2) != "R" and len(m.group(1)) == 3:
                out.append((int(m.group(1), 16), bytes.fromhex(m.group(2))))
            continue
        m = CANDUMP[1].search(ln)
        if m and len(m.group(1)) == 3:
            out.append((int(m.group(1), 16), bytes.fromhex(m.group(3).replace(" ", ""))))
    return out


STM32CAN = re.compile(r"Standard ID:([0-9A-Fa-f]+) DLC: (\d+)(?: buf: ?((?:0x[0-9A-Fa-f]{1,2} ?)*))?")


def parse_stm32can(text):
    """pazi88/STM32_CAN example Read's Serial output ('Channel:0 Standard
    ID:1A5 DLC: 2 buf: 0x3 0x41'; hex without leading zeros) -> [(ident, data)]."""
    out = []
    for ln in text.splitlines():
        m = STM32CAN.search(ln)
        if m and "REMOTE" not in ln:
            data = bytes(int(x, 16) for x in (m.group(3) or "").split())
            if len(data) == int(m.group(2)):
                out.append((int(m.group(1), 16), data))
    return out


class SerialLogPeer:
    """The peer's frame log as text lines on a serial port (Blue Pill USART1
    through the XIAO's debugprobe UART bridge), parsed with `parse`."""

    def __init__(self, lines, parse=parse_stm32can):
        self.lines, self.parse = lines, parse
        self.log = []

    def collect(self, seconds):
        while True:
            ln = self.lines.readline(seconds)
            if ln is None:
                break
            self.log.append(ln)
        return self.parse("\n".join(self.log))

    def close(self):
        getattr(self.lines, "close", lambda: None)()


def frames_for(seed, n):
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        out.append((rnd.getrandbits(11), rnd.randbytes(rnd.randint(0, 8))))
    return out


def fmt(f):
    return f"{f[0]:03X}#{f[1].hex().upper()}"


class PythonCanPeer:
    """The peer through python-can (gs_usb on a Mac with libusb, socketcan on Linux)."""

    def __init__(self, spec, bitrate):
        import can as pycan
        iface, _, chan = spec.partition(":")
        kw = {"interface": iface, "bitrate": bitrate}
        if chan:
            kw["channel"] = int(chan) if chan.isdigit() else chan
        self.bus = pycan.Bus(**kw)
        self.pycan = pycan
        self.log = []

    def collect(self, seconds):
        t0 = time.monotonic()
        while time.monotonic() - t0 < seconds:
            m = self.bus.recv(0.1)
            if m is not None and not m.is_extended_id and not m.is_remote_frame:
                self.log.append(f"({m.timestamp:.6f}) can0 {m.arbitration_id:03X}#{bytes(m.data).hex().upper()}")
        return parse_candump("\n".join(self.log))

    def send(self, frame):
        self.bus.send(self.pycan.Message(arbitration_id=frame[0], data=frame[1], is_extended_id=False))
        self.log.append(f"sent {fmt(frame)}")

    def close(self):
        self.bus.shutdown()


def setup_tx(chip, div):
    cfg = EngineConfig(clkdiv=div, out_base=TXD, set_base=TXD, set_count=1, in_base=RXD,
                       jmp_pin=RXD, out_right=True, in_right=True, autopull=True, timeout=275)
    chip.write(A_CTRL, 0)
    chip.write(A_PIN_SET, 1 << TXD)               # recessive before the pin is driven
    chip.write(A_PIN_OE, 1 << TXD)
    for a_, v in setup_writes(0, program("can_tx"), 0, cfg):
        chip.write(a_, v)
    chip.write(A_FLAG_CLR, CAN_LOST)
    chip.write(A_CTRL, ctrl(enable=1, restart=1, flush=1))


def send_frame(chip, frame, sleep, bit_s, timeout=0.5):
    words = can.tx_words(*frame)
    chip.write(A_RAM_ADDR, 0)
    chip.write(A_RAM_DATA, *words)
    chip.write(A_DMA0_ADDR, 0)
    chip.write(A_DMA0_COUNT, len(words))
    st = engine_base(0) + R_STATUS
    sleep(len(words) * 8 * bit_s)
    t0 = time.monotonic()
    while not (chip.read(st) >> 8) & 7:
        if time.monotonic() - t0 > timeout:
            return None
        sleep(20 * bit_s)
    return chip.read(engine_base(0) + R_FIFO)


def setup_rx(chip, div):
    cfg = EngineConfig(clkdiv=div, set_base=TXD, set_count=1, in_base=RXD, jmp_pin=RXD,
                       push_thresh=14, pull_thresh=4, crc_in=True, crc_poly=can.CRC15_POLY << 1,
                       timeout=19)
    chip.write(A_CTRL, 0)
    chip.write(A_PIN_SET, 1 << TXD)
    chip.write(A_PIN_OE, 1 << TXD)
    for a_, v in setup_writes(0, program("can_rx"), 0, cfg):
        chip.write(a_, v)
    chip.write(A_DMA0_ADDR, 0x8000)                # RX into the packet RAM from word 0
    chip.write(A_DMA0_COUNT, 1000)
    chip.write(A_CTRL, ctrl(enable=1, restart=1, flush=1))


def run_tx(chip, link, ev, rate, frames, peer_obj, peer_log, wait):
    div = RATES[rate][0]
    setup_tx(chip, div)
    sleep = devbus.sleeper(link)
    bit_s = 1 / rate
    res = []
    for f in frames:
        tail = send_frame(chip, f, sleep, bit_s)
        acked = tail is not None and (tail >> 7) & 1 == 0
        lost = bool(chip.read(A_FLAGS) & CAN_LOST)
        if lost:
            chip.write(A_FLAG_CLR, CAN_LOST)
        res.append({"frame": fmt(f), "tail": tail, "acked": acked, "lost_arbitration": lost})
        ev.log(f"  sent {fmt(f):22s} ACK slot {'dominant (ACKed)' if acked else 'recessive (no ACK)'}"
               + ("; lost arbitration" if lost else ""))
        sleep(12 * bit_s)
    chip.write(A_CTRL, 0)
    if peer_obj is not None:
        logged = peer_obj.collect(1.0)
        text = "\n".join(peer_obj.log)
    else:
        ev.log("Stop candump on the peer's computer and save its output; press Enter when the "
               "file given with --peer-log is complete.")
        wait()
        if not peer_log or not os.path.exists(peer_log):
            raise RuntimeError("no peer log: give --peer-log FILE (candump -L or -t z output)")
        with open(peer_log) as fh:
            text = fh.read()
        logged = parse_candump(text)
    ours = set(frames)
    seen = [x for x in logged if x in ours or x[0] in {f[0] for f in frames}]
    return res, seen, text


def run_rx(chip, link, ev, rate, frames, peer_obj, script, wait):
    div = RATES[rate][1]
    setup_rx(chip, div)
    devbus.sleeper(link)(20 / rate)               # can_rx waits for a recessive bus first
    if peer_obj is not None:
        for f in frames:
            peer_obj.send(f)
            devbus.sleeper(link)(200 / rate)
        text = "\n".join(peer_obj.log)
    else:
        lines = [f"cansend can0 {fmt(f)}" for f in frames]
        text = "\n".join(["#!/bin/sh", "# frames for pemu.can_peer rx; run on the peer's computer",
                          "set -e"] + [ln + " && sleep 0.05" for ln in lines]) + "\n"
        if script:
            with open(script, "w") as fh:
                fh.write(text)
        ev.log(f"Run on the peer's computer: sh {script or '<script>'} ({len(frames)} cansend lines; "
               "they are also in the witness, logs/peer-script.sh). Press Enter when it has finished.")
        wait()
    devbus.sleeper(link)(0.01)
    addr = chip.read(A_DMA0_ADDR) & 0x3FF
    words = chip.ram_read(0, addr) if addr else []
    chip.write(A_CTRL, 0)
    got = []
    for fw in can.rx_split(words):
        try:
            i, d, _ = can.rx_decode(fw)
            got.append({"frame": fmt((i, d)), "status": fw[-1], "ok": True})
        except can.CanError as e:
            got.append({"frame": None, "status": fw[-1], "ok": False, "error": str(e)})
    return words, got, text


def run(link, out, argv=None, a=None, direction="tx", rate=500_000, n=20, seed=None, bus="transceiver",
        peer_obj=None, peer_log=None, script=None, wait=input, out_dir=None, bitstream=None):
    ev = devbus.Evidence("can_peer", out, argv, out_dir, bitstream,
                         ("Chronium CAN transmit -> " if direction == "tx" else "CAN receive by Chronium <- ")
                         + "a real CAN controller (peer named in the notes)",
                         "CAN peer (see the notes): " + BUS_LABEL[bus])
    if a is not None:
        peer.record(ev, a, "can_stm32" if "STM32_CAN" in a.peer_fw else "can",
                    {"bus": bus, "bus_label": BUS_LABEL[bus]})
    ev.notes.append("CAN bus: " + BUS_LABEL[bus] + ".")
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    if rate not in RATES:
        raise SystemExit(f"--rate: one of {sorted(RATES)}")
    seed = random.randrange(1 << 32) if seed is None else seed
    frames = frames_for(seed, n)
    ev.log(f"{direction}: {n} standard data frames at {rate / 1e3:g} kbit/s, seed {seed}; "
           f"TXD JA7 (pin 4), RXD JC3 (pin 11); bus: {BUS_LABEL[bus]}")
    res = {"direction": direction, "rate": rate, "seed": seed, "bus": bus,
           "frames": [fmt(f) for f in frames]}
    try:
        if direction == "tx":
            sent, seen, text = run_tx(chip, link, ev, rate, frames, peer_obj, peer_log, wait)
            ev.texts.append(("logs/peer.txt", text if text.endswith("\n") else text + "\n"))
            want = frames
            res.update(sent=sent, peer_logged=[fmt(f) for f in seen])
            res["not_acked"] = sum(not s["acked"] for s in sent)
            res["peer_missing"] = sum(f not in seen for f in want)
            res["peer_extra"] = max(0, len(seen) - len(want))
            res["peer_order_ok"] = seen == want
            res["go"] = res["not_acked"] == 0 and res["peer_missing"] == 0 and res["peer_extra"] == 0 \
                and res["peer_order_ok"]
            ev.log(f"Chronium saw {n - res['not_acked']} of {n} frames ACKed; the peer logged "
                   f"{len(seen)} matching frames ({res['peer_missing']} missing, {res['peer_extra']} extra, "
                   f"order {'same' if res['peer_order_ok'] else 'DIFFERENT'})")
            ev.limit("frames not ACKed (Chronium's view of the ACK slot)", 0, 0, "",
                     "the GO rule (docs/board-txrx.md)", ["result", "not_acked"])
            ev.limit("frames missing from the peer's log", 0, 0, "", "the GO rule", ["result", "peer_missing"])
            ev.limit("extra frames with our IDs in the peer's log", 0, 0, "", "the GO rule",
                     ["result", "peer_extra"])
        else:
            words, got, text = run_rx(chip, link, ev, rate, frames, peer_obj, script, wait)
            ev.texts.append(("logs/peer-script.sh", text))
            dec = [g["frame"] for g in got]
            want = [fmt(f) for f in frames]
            res.update(words=words, received=got)
            res["errors_reported"] = sum(not g["ok"] for g in got)
            res["duplicates"] = len(dec) - len(set(dec))
            res["missing"] = sum(w not in dec for w in want)
            res["order_ok"] = dec == want
            res["go"] = res["order_ok"] and res["errors_reported"] == 0
            ev.log(f"Chronium decoded {len(dec)} frames: {res['missing']} missing, {res['duplicates']} "
                   f"repeated (a repeat means the sender saw no ACK), {res['errors_reported']} with an "
                   f"error; order {'same' if res['order_ok'] else 'DIFFERENT'}")
            for g in got:
                ev.log(f"  received {g['frame'] or '(error ' + g.get('error', '') + ')'}")
            ev.limit("frames missing", 0, 0, "", "the GO rule (docs/board-txrx.md)", ["result", "missing"])
            ev.limit("frames repeated (sender saw no ACK)", 0, 0, "",
                     "ISO 11898-1: a transmitter repeats a frame that was not acknowledged",
                     ["result", "duplicates"])
            ev.limit("frames with an error reported by can_rx", 0, 0, "", "the GO rule",
                     ["result", "errors_reported"])
    except (RuntimeError, devbus.BusError) as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result=dict(res, go=False, error=str(e)))
        return 1
    if a is not None:
        want_txt = []
        for i, d in frames:
            want_txt += [f"Identifier: {i} ({i:#05x})", f"Data length code: {len(d)}"]
            want_txt += [f"Data byte {k}: {b:#04x}" for k, b in enumerate(d)]
        peer.attach_capture(ev, a, ["can=id", "can=dlc", "can=data"], want_txt)
    ev.log(("GO" if res["go"] else "NO-GO") + f": CAN {direction} at {rate / 1e3:g} kbit/s, {n} frames")
    ev.save(result=res)
    return 0 if res["go"] else 1


def main(argv=None, link=None, out=None, peer_obj=None, wait=input):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.can_peer", description=__doc__.split("\n")[0])
    p.add_argument("direction", choices=("tx", "rx"), help="tx: Chronium sends; rx: the peer sends")
    devbus.common_args(p)
    p.add_argument("--rate", type=int, default=500_000, help="bit rate (1000000, 500000, 250000)")
    p.add_argument("--frames", type=int, default=20)
    p.add_argument("--seed", type=int)
    p.add_argument("--bus", choices=tuple(BUS_LABEL), default="transceiver")
    p.add_argument("--peer-log", help="tx: the peer's candump output (-L or -t z), read after the run")
    p.add_argument("--peer-can", help="python-can INTERFACE[:CHANNEL] for the peer, e.g. gs_usb:0 "
                                      "(logs and sends live; needs python-can)")
    p.add_argument("--peer-serial", help="tx: the Blue Pill's Serial log (STM32_CAN example Read) on "
                                         "this port, e.g. the XIAO debugprobe's UART (115200)")
    p.add_argument("--script", default="can-rx-frames.sh", help="rx: where to write the cansend script")
    peer.add_args(p, "can_stm32")
    a = p.parse_args(argv)
    if peer_obj is None and a.peer_can:
        peer_obj = PythonCanPeer(a.peer_can, a.rate)
        if a.peer_fw == peer.PEERS["can_stm32"]["fw"]:
            d = peer.PEERS["can"]
            a.peer_board, a.peer_fw, a.peer_fw_url, a.peer_fw_version = d["board"], d["fw"], d["url"], d["version"]
    elif peer_obj is None and a.peer_serial:
        peer_obj = SerialLogPeer(peer.SerialLines(a.peer_serial))
    if a.direction == "rx" and peer_obj is not None and not hasattr(peer_obj, "send"):
        raise SystemExit("rx needs a peer that sends chosen frames (--peer-can, or the cansend script); "
                         "the Blue Pill's stock STM32_CAN examples cannot (docs/board-txrx.md)")
    lk = devbus.connect(a, link)
    try:
        return run(lk, out, argv if argv is not None else sys.argv[1:], a, a.direction, a.rate,
                   a.frames, a.seed, a.bus, peer_obj, a.peer_log, a.script, wait, a.out, a.bit)
    finally:
        getattr(peer_obj, "close", lambda: None)()


if __name__ == "__main__":
    sys.exit(main())
