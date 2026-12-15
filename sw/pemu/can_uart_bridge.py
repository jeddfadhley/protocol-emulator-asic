"""The CAN -> UART bridge on the board: a real CAN controller sends, Chronium
acknowledges each frame and forwards it on its UART pin with the host idle
(docs/can-uart-bridge.md).

    cd sw
    python3 -m pemu.can_uart_bridge --seconds 0.3
        # set up, leave the board alone for 0.3 s, then read the packet RAM
    python3 -m pemu.can_uart_bridge --seconds 0.3 --capture can-uart.sr \\
        --ch-rxd D0 --ch-txd D1 --ch-uart D2
        # also judge a sigrok capture of the bus, TXD and the UART pin

The peer is an STM32F103 "Blue Pill" with its bxCAN controller, running the
unmodified STM32_CAN example Write (pazi88/STM32_CAN @ 3fe2247, 500 kbit/s):
five data frames every 50 ms, 0x1A5, 0x1AC32CF5 (extended), 0xA63
(extended), 0x23 and 0x55, all DLC 8, with a counter that steps once per
loop. The example sends each frame once (the library's begin() turns
automatic retransmission off), so a frame Chronium does not acknowledge is
lost and shows as a gap in the counter.

Wiring (Basys 3; as pemu.can_peer): JA7 (pin 4, TXD, push-pull, recessive =
high) -> transceiver A D; transceiver A R -> JC3 (pin 11, RXD); A's 3.3 V and
GND from JA6/JA5. Blue Pill PA12 (CAN_TX) -> transceiver B D, B R -> PA11
(CAN_RX), B from the Blue Pill's 3.3 V. CANH-CANH, CANL-CANL, 120 Ohm at each
end. UART out: JB8 (pin 13). Capture (sigrok-pico on the XIAO, or any sigrok
device): RXD (JC3), TXD (JA7), UART (JB8), GND.

What is checked:
- readback (always): the packet RAM ring holds every record the receiver
  wrote; each must parse, have a good CRC and status 0xFF; with
  --expect write-example the frames must be the example's five, in order,
  with no step of the counter missing; and the transmitter's DMA pointer
  must have reached the receiver's (every record was sent on the UART).
- capture (--capture): sigrok's `can` decoder on RXD and `uart` decoder on
  the UART pin, unmodified; every acknowledged frame on the bus must have
  its record on the UART, and every latency from Chronium's ACK edge on TXD
  to the record's first start bit must be inside the predicted window
  (pemu.can_bridge.latency_window), widened by one sample each side.

Exit status 0 = GO, 1 = NO-GO.
"""

import argparse
import asyncio
import sys

from . import can_bridge as C
from . import devbus
from .model import A_CTRL, A_DMA0_ADDR, A_DMA1_ADDR

PEER = {"board": "STM32F103C8 'Blue Pill' (bxCAN) + SN65HVD230 transceiver",
        "fw": "pazi88/STM32_CAN example Write, unmodified",
        "url": "https://github.com/pazi88/STM32_CAN/tree/3fe2247/examples/Write",
        "version": "3fe2247 on STM32duino Arduino_Core_STM32 3.1.0", "licence": "GPL-3.0 (library)"}


def write_example(counter):
    """The five frames of one loop of the Write example."""
    c = counter & 0xFF
    return [C.Frame(0x1A5, bytes([0x03, 0x41, 0x11, c, 0, 0, 0, 0])),
            C.Frame(0x1AC32CF5, bytes([0x03, 0x41, 0x11, 0x21, 0, c, 0, 0xFF]), ext=True),
            C.Frame(0xA63, bytes([0x63, 0x49, 0x11, 0x22, 0, 0, c, 0]), ext=True),
            C.Frame(0x23, bytes([0x03, 0x41, 0x11, 0x33, 0, 0, 0, c])),
            C.Frame(0x55, bytes([0x03, 0x44, 0x31, 0x53, 0, c, 0, 0]))]


def ring_records(words, wp):
    """The records in the ring, oldest first. `words` is the whole 1,024-word
    RAM, `wp` the receiver's next write address. A record is a run of words
    of at most 8 bits ended by a status word (0xFFFF or 0xFFFE) and 4 pads;
    the oldest one may be cut by the wrap and is dropped."""
    seq = words[wp:] + words[:wp]
    out, cur, i, synced = [], [], 0, False
    pads = [0xFFFF] * 4
    while i < len(seq):
        w = seq[i]
        if w <= 0xFF:
            cur.append(w)
            i += 1
        elif w in (0xFFFF, 0xFFFE) and seq[i + 1:i + 5] == pads:
            if synced and cur:
                out.append(cur + [w & 0xFF])
            synced, cur, i = True, [], i + 5
        elif seq[i:i + 4] == pads:      # the 4 pads the host wrote at setup
            synced, cur, i = True, [], i + 4
        else:                           # junk the receiver never wrote
            synced, cur, i = False, [], i + 1
    return out


def check_write_example(frames):
    """frames: [Frame] as received. Returns (first counter, missing frames,
    wrong frames) against the example's loops; the first loop seen may be
    partial (the run can start mid-loop)."""
    if not frames:
        return None, 0, 0
    order = [(f.ident, f.ext) for f in write_example(0)]
    try:
        pos = order.index((frames[0].ident, frames[0].ext))
    except ValueError:
        return None, 0, len(frames)
    counter = frames[0].data[[3, 5, 6, 7, 5][pos]]
    first, missing, wrong, k = counter, 0, 0, 0
    while k < len(frames):
        want = write_example(counter)[pos]
        f = frames[k]
        if f.key() == want.key():
            k += 1
        elif (f.ident, f.ext) in order:
            missing += 1        # this one never came: the next expected is later
        else:
            wrong += 1
            k += 1
        pos += 1
        if pos == 5:
            pos, counter = 0, (counter + 1) & 0xFF
        if missing > 10 * len(frames):
            break
    return first, missing, wrong


def _bit(name, probes):
    if name in probes:
        return probes[name]
    if name.upper().startswith("D") and name[1:].isdigit():
        return int(name[1:])
    raise SystemExit(f"channel {name!r} not in the capture ({sorted(probes)})")


def run(link, out, argv=None, a=None, wait=input, out_dir=None, bitstream=None):
    rate, div = a.rate, a.uart_div
    ev = devbus.Evidence("can_uart_bridge", out, argv, out_dir, bitstream,
                         "CAN -> UART bridge on Chronium, a real CAN controller sending",
                         probe="sigrok capture (see the notes)" if a.capture else "none")
    ev.data["peer"] = dict(PEER, fw_sha256=a.peer_fw_sha)
    ev.notes.append(f"Peer: {PEER['board']}, firmware {PEER['fw']} ({PEER['url']}, {PEER['version']}); "
                    + (f"image SHA-256 {a.peer_fw_sha}." if a.peer_fw_sha else
                       "the flashed image is not tied to this run (no --peer-fw-sha)."))
    ev.notes.append("CAN bus through two SN65HVD230 3.3 V transceivers, 120 Ohm at each end.")
    if a.note:
        ev.notes.append(a.note)
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip) or C.CLOCK
    lo, hi = C.latency_window(rate, div)
    ev.log(f"CAN {rate / 1e3:g} kbit/s on RXD JC3 (pin 11), ACK on TXD JA7 (pin 4); UART "
           f"{C.baud(div) / 1e6:g} Mbaud 8N1 on JB8 (pin 13); predicted latency (ACK edge on TXD -> "
           f"first start bit) {lo}-{hi} clocks = {lo / hz * 1e6:.3f}-{hi / hz * 1e6:.3f} us at {hz / 1e6:g} MHz")
    res = {"rate": rate, "uart_div": div, "baud": C.baud(div), "window_clocks": [lo, hi], "clock_hz": hz}
    try:
        b = __import__("pemu.fpga", fromlist=["_Bench"])._Bench(chip)
        asyncio.run(C.setup(b, rate, div, base=0, junk=True))
        ev.log(f"bridge running; the host now leaves the board alone for {a.seconds:g} s"
               + (" (start the capture now)" if a.capture else ""))
        devbus.sleeper(link)(a.seconds)
        rx_ptr = chip.read(A_DMA0_ADDR) & 0x3FF
        tx_ptr = chip.read(A_DMA1_ADDR) & 0x3FF
        chip.write(A_CTRL, 0)
        words = chip.ram_read(0, 1024)
    except devbus.BusError as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result=dict(res, go=False, error=str(e)))
        return 1
    recs = ring_records(words, rx_ptr)
    parsed = [C.parse_record(r) for r in recs]
    ok = [bool(p and p["status"] == C.STATUS_OK and p["crc_ok"]) for p in parsed]
    # The engines start at a random moment of the peer's traffic: a frame
    # already on the bus then is read from its middle. Records before the
    # first good one are counted apart and do not decide GO.
    first = ok.index(True) if True in ok else len(ok)
    good = [p for p, g in zip(parsed, ok) if g]
    res.update(rx_ptr=rx_ptr, tx_ptr=tx_ptr, ring=words, records=[bytes(r).hex() for r in recs])
    res["records_good"] = len(good)
    res["records_startup"] = first
    res["records_bad"] = len(recs) - first - len(good)
    res["tx_behind_words"] = (rx_ptr - tx_ptr) % 1024
    for p in good[:12]:
        f = p["frame"]
        ev.log(f"  forwarded {f!r}")
    if len(good) > 12:
        ev.log(f"  ... {len(good) - 12} more")
    ev.log(f"packet RAM: {len(recs)} records ({len(good)} good, {res['records_bad']} bad after the first good "
           f"one, {first} before it: a frame caught mid-way at start-up); "
           f"receiver at word {rx_ptr}, transmitter DMA at word {tx_ptr}")
    go = len(good) >= a.min_frames and res["records_bad"] == 0 and res["tx_behind_words"] == 0
    ev.limit("frames forwarded (good records in the packet RAM)", a.min_frames, 1 << 20, "",
             "--min-frames", ["result", "records_good"])
    ev.limit("records with an error or a bad CRC, after the first good one", 0, 0, "",
             "the GO rule (docs/can-uart-bridge.md)",
             ["result", "records_bad"])
    ev.limit("words written but not yet read by the UART engine's DMA", 0, 0, "words",
             "every record was sent", ["result", "tx_behind_words"])
    if a.expect == "write-example":
        first, missing, wrong = check_write_example([p["frame"] for p in good])
        res.update(first_counter=first, missing=missing, wrong=wrong)
        ev.log(f"Write example: first counter {first}, {missing} frames missing (not acknowledged), "
               f"{wrong} unexpected")
        go = go and first is not None and missing == 0 and wrong == 0
        ev.limit("Write example frames missing (a frame not ACKed is not repeated)", 0, 0, "",
                 "STM32_CAN begin(): no automatic retransmission", ["result", "missing"])
        ev.limit("frames that are not the Write example's", 0, 0, "", "the GO rule", ["result", "wrong"])
    if a.capture:
        if not a.no_wait:
            ev.log("Stop the capture and save it as " + a.capture + "; press Enter when the file is complete.")
            wait()
        from .bridge_measure import read_capture
        samples, srate, probes = read_capture(a.capture)
        ev.data["capture"] = {"file": a.capture, "sha256": devbus.sha256_file(a.capture),
                              "samplerate": srate, "samples": len(samples)}
        rxd, txd, ub = _bit(a.ch_rxd, probes), _bit(a.ch_txd, probes), _bit(a.ch_uart, probes)
        cf, ubytes, problems = C.sigrok_decode(samples, srate, rxd, ub, rate, C.baud(div, hz))
        j = C.judge(cf, ubytes, srate, div, hz, end=len(samples))
        lats = C.capture_latencies(samples, srate, txd, ubytes, rate, div, hz)
        tol = 1 / srate + a.skew_ns * 1e-9
        win = (lo / hz - tol, hi / hz + tol)
        free = [s for s, busy in lats if not busy]
        outside = [s for s in free if not win[0] <= s <= win[1]]
        res["capture"] = {"can_frames": j["can_frames"], "acked": j["acked"], "records": j["records"],
                          "mismatches": j["mismatches"], "extra_records": j["extra_records"],
                          "error_records": j["error_records"], "rows": j["rows"],
                          "problems": problems[:50], "latencies_s": [s for s, _ in lats],
                          "busy": sum(busy for _, busy in lats), "outside_window": len(outside),
                          "window_s": list(win)}
        ev.log(f"capture: sigrok read {j['can_frames']} CAN frames ({j['acked']} ACKed) and "
               f"{j['records']} UART records; {j['mismatches']} mismatches, {len(problems)} decoder warnings")
        if free:
            ev.log(f"latency ACK -> UART: {min(free) * 1e6:.3f}-{max(free) * 1e6:.3f} us over {len(free)} "
                   f"frames (window {win[0] * 1e6:.3f}-{win[1] * 1e6:.3f} us); {len(outside)} outside; "
                   f"{res['capture']['busy']} started behind the previous record")
        go = go and j["acked"] > 0 and j["mismatches"] == 0 and j["extra_records"] == 0 and not outside \
            and len(free) > 0
        ev.limit("capture: ACKed CAN frames without their UART record", 0, 0, "", "the GO rule",
                 ["result", "capture", "mismatches"])
        ev.limit("capture: latencies outside the predicted window", 0, 0, "",
                 "pemu.can_bridge.latency_window, +- one sample", ["result", "capture", "outside_window"])
    res["go"] = go
    ev.log(("GO" if go else "NO-GO") + f": CAN -> UART at {rate / 1e3:g} kbit/s, {len(good)} frames forwarded")
    ev.save(result=res)
    return 0 if go else 1


def main(argv=None, link=None, out=None, wait=input):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.can_uart_bridge", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--rate", type=int, default=500_000, choices=C.RATES, help="CAN bit rate")
    p.add_argument("--uart-div", type=int, default=C.UART_DIV,
                   help="UART engine CLKDIV: baud = clock / (8 (div + 1)); 3 = 1.5625 Mbaud")
    p.add_argument("--seconds", type=float, default=0.3,
                   help="how long the host leaves the board alone (the ring holds ~50 Write-example frames)")
    p.add_argument("--expect", choices=("write-example", "none"), default="write-example")
    p.add_argument("--min-frames", type=int, default=5)
    p.add_argument("--capture", help="sigrok session file (.sr) of RXD, TXD and the UART pin")
    p.add_argument("--ch-rxd", default="D0")
    p.add_argument("--ch-txd", default="D1")
    p.add_argument("--ch-uart", default="D2")
    p.add_argument("--skew-ns", type=float, default=5.0,
                   help="allowed difference between the TXD and UART pad and probe delays")
    p.add_argument("--no-wait", action="store_true",
                   help="the capture file is already complete (do not wait for Enter)")
    p.add_argument("--peer-fw-sha", help="SHA-256 of the image flashed on the Blue Pill")
    p.add_argument("--note", help="free text for the witness notes")
    a = p.parse_args(argv)
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a, wait, a.out, a.bit)


if __name__ == "__main__":
    sys.exit(main())
