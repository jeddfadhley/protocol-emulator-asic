"""SPI both ways between Chronium and an RP2040 running Raspberry Pi's own
pico-examples (spi_master_slave, tag sdk-2.3.1), unmodified.

    cd sw
    python3 -m pemu.spi_rp2040 controller --bit pemu_basys3.bit      # Pico runs spi_slave
    python3 -m pemu.spi_rp2040 controller --rates 250,1000,3125 --pages 4
    python3 -m pemu.spi_rp2040 device --bit pemu_basys3.bit          # Pico runs spi_master

controller: Chronium is the SPI controller (sw/programs/spi_master.pasm,
mode 0) and the Pico's PL022 is the peripheral (pico-examples spi_slave).
Chronium sends 256 seeded random bytes per page, one byte per chip-select
pulse (the PL022 in mode 0 needs CSn high between bytes), at each SCK rate.
The Pico prints every page it received on its USB port; Chronium reads the
Pico's fixed reply ~i (0xFF, 0xFE, ...) on MISO. Both are compared byte for
byte. Wiring: JA1 SCK -> GP18, JA2 MOSI -> GP16 (SPI0 RX), JA3 MISO <- GP19
(SPI0 TX), JA4 CS -> GP17, GND.

device: the Pico's PL022 is the controller (pico-examples spi_master: 256
bytes 0..255 at 1 MHz every 10 s, CSn pulsed between bytes) and Chronium is
the device (sw/programs/spi_device.pasm), received bytes going into the
packet RAM by DMA. Chronium answers each page with two seeded bytes from its
TX FIFO and then its idle byte (the X register, seeded per page); the Pico
prints what it read on MISO. Why only two FIFO bytes: the engine's one DMA
channel carries the received bytes, and spi_device pulls a reply byte both
after each byte and when CSn falls, so with CSn pulsed per byte every second
FIFO byte is skipped (the host fills [r0, pad, r1, pad]); the stock
firmware runs only at 1 MHz. Wiring: GP18 SCK -> JC2 (pin 10), GP19 MOSI ->
JC1 (pin 9), GP17 CSn -> JC3 (pin 11), GP16 MISO <- JA1 (pin 0), GND.

Exit status 0 = GO (every page: 0 byte errors both ways), 1 = NO-GO.
"""

import argparse
import random
import re
import sys
import time

from . import devbus, peer
from .host import EngineConfig, ctrl, setup_writes
from .model import (A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_PIN_OE, A_PIN_SET, R_FIFO, engine_base)
from .scenarios import program

PAGE = 256
RATES_KHZ = (250, 1000, 3125)
DEV_MISO, DEV_IN = 0, 9            # device role: MISO JA1; MOSI JC1, SCK JC2, CSn JC3
SLAVE_REPLY = bytes((~i) & 0xFF for i in range(PAGE))
MASTER_SENDS = bytes(range(PAGE))
HEADER = re.compile(r"read page (\d+) from the (MOSI|MISO) line")


def read_page(lines, timeout):
    """The next 'read page N from the ... line:' block -> (N, line, bytes)."""
    t0 = time.monotonic()
    while True:
        left = timeout - (time.monotonic() - t0)
        ln = lines.readline(max(0.0, left))
        if ln is None:
            raise RuntimeError(f"no page printed by the peer within {timeout:g} s")
        m = HEADER.search(ln)
        if not m:
            continue
        got = bytearray()
        while len(got) < PAGE:
            ln = lines.readline(2.0)
            if ln is None:
                raise RuntimeError(f"page {m.group(1)}: the printout stopped after {len(got)} bytes")
            got += bytes(int(x, 16) for x in ln.split())
        return int(m.group(1)), m.group(2), bytes(got[:PAGE])


def errors(a, b):
    return sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))


# ---------------------------------------------------------------- controller

def run_controller(link, chip, hz, ev, lines, rates, pages, seed, page_timeout):
    spi = devbus.Spi(chip, rates[0], hz)
    res = []
    lines.drain() if hasattr(lines, "drain") else None
    for ri, khz in enumerate(rates):
        spi.set_speed(khz, hz)
        ev.log(f"SCK {spi.sck_hz / 1e6:.4g} MHz: {pages} page(s) of {PAGE} bytes, CS pulsed per byte")
        for k in range(pages):
            s = seed + 1000 * ri + k
            data = random.Random(s).randbytes(PAGE)
            miso = b"".join(spi.xfer([x]) for x in data)
            n, which, printed = read_page(lines, page_timeout)
            r = {"sck_hz": spi.sck_hz, "seed": s, "sent": data.hex(), "miso": miso.hex(),
                 "peer_page": n, "peer_line": which, "peer_received": printed.hex(),
                 "mosi_errors": errors(printed, data), "miso_errors": errors(miso, SLAVE_REPLY)}
            res.append(r)
            ev.log(f"  page {k} (seed {s}): Pico printed page {n}: {r['mosi_errors']} MOSI byte errors; "
                   f"MISO ~i: {r['miso_errors']} byte errors")
    return res


# ---------------------------------------------------------------- device

def device_expected(r0, r1, fill):
    return bytes([r0, r1]) + bytes([fill]) * (PAGE - 2)


def arm_device(chip, r0, r1, fill):
    cfg = EngineConfig(clkdiv=0, out_base=DEV_MISO, set_base=DEV_MISO, set_count=1, in_base=DEV_IN,
                       jmp_pin=DEV_IN + 2, autopush=True, push_thresh=8, x=fill << 8)
    chip.write(A_CTRL, 0)
    for a_, v in setup_writes(0, program("spi_device"), 0, cfg):
        chip.write(a_, v)
    chip.write(A_CTRL, ctrl(flush=1))
    for b in (r0, 0x00, r1, 0x00):                 # [r0, pad, r1, pad]: see the module text
        chip.write(engine_base(0) + R_FIFO, b << 8)
    chip.write(A_DMA0_ADDR, 0x8000)                # RX from word 0
    chip.write(A_DMA0_COUNT, PAGE)
    chip.write(A_CTRL, ctrl(enable=1, restart=1))


def run_device(link, chip, hz, ev, lines, pages, seed, page_timeout):
    chip.write(A_PIN_SET, 0)
    chip.write(A_PIN_OE, 0)                        # MISO is driven only while selected
    ev.log("Chronium spi_device: MOSI JC1 (pin 9), SCK JC2 (pin 10), CSn JC3 (pin 11), MISO JA1 (pin 0)")
    n0, which, _ = read_page(lines, page_timeout)  # a page just ended: 10 s until the next
    ev.log(f"Pico printed page {n0}; arming for the next")
    res = []
    for k in range(pages):
        s = seed + k
        rnd = random.Random(s)
        r0, r1, fill = rnd.getrandbits(8), rnd.getrandbits(8), rnd.getrandbits(8)
        arm_device(chip, r0, r1, fill)
        n, which, printed = read_page(lines, page_timeout)
        left = chip.read(A_DMA0_COUNT)
        got = bytes(w & 0xFF for w in chip.ram_read(0, PAGE - left)) if left < PAGE else b""
        want = device_expected(r0, r1, fill)
        r = {"seed": s, "reply": [r0, r1], "fill": fill, "peer_page": n, "peer_line": which,
             "received": got.hex(), "peer_received": printed.hex(),
             "mosi_errors": errors(got, MASTER_SENDS), "miso_errors": errors(printed, want),
             "bytes_received": len(got)}
        res.append(r)
        ev.log(f"  page {n} (seed {s}): Chronium received {len(got)} bytes, {r['mosi_errors']} "
               f"errors vs 00..ff; Pico read {r['miso_errors']} wrong of {r0:02x} {r1:02x} "
               f"then {fill:02x} x 254")
    chip.write(A_CTRL, 0)
    return res


def run(link, out, argv=None, a=None, role="controller", rates=RATES_KHZ, pages=3, seed=None,
        lines=None, out_dir=None, bitstream=None, page_timeout=15.0):
    row = "spi_slave" if role == "controller" else "spi_master"
    title = ("Chronium SPI controller -> an RP2040 PL022 peripheral (pico-examples spi_slave)"
             if role == "controller" else
             "An RP2040 PL022 controller (pico-examples spi_master) -> Chronium SPI device")
    ev = devbus.Evidence("spi_rp2040", out, argv, out_dir, bitstream, title,
                         "Raspberry Pi Pico running " + peer.PEERS[row]["fw"] + ", unmodified")
    if a is not None:
        peer.record(ev, a, row)
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    seed = random.randrange(1 << 32) if seed is None else seed
    ev.log(f"role: Chronium is the SPI {role}; seed {seed}")
    try:
        if role == "controller":
            res = run_controller(link, chip, hz, ev, lines, rates, pages, seed, page_timeout)
        else:
            res = run_device(link, chip, hz, ev, lines, pages, seed, page_timeout)
    except (RuntimeError, devbus.BusError) as e:
        ev.log(f"NO-GO: {e}")
        peer.save_transcript(ev, lines)
        ev.save(result={"go": False, "error": str(e), "role": role})
        return 1
    want = pages * (len(rates) if role == "controller" else 1)
    go = len(res) == want and all(r["mosi_errors"] == 0 and r["miso_errors"] == 0 for r in res)
    bytes_ok = sum(2 * PAGE for r in res if r["mosi_errors"] == 0 and r["miso_errors"] == 0)
    ev.log(("GO" if go else "NO-GO") + f": {len(res)} page(s), "
           f"{sum(r['mosi_errors'] for r in res)} MOSI and {sum(r['miso_errors'] for r in res)} "
           f"MISO byte errors ({bytes_ok:,} bytes checked clean)")
    rule = "the GO rule: every byte equal (docs/board-txrx.md)"
    ev.limit("MOSI byte errors, every page", 0, 0, "", rule, ["pages"], "mosi_errors")
    ev.limit("MISO byte errors, every page", 0, 0, "", rule, ["pages"], "miso_errors")
    if role == "controller":
        ev.limit("SCK (set by the program, not measured on the wire)", None, 125e6 / 12, "Hz",
                 "RP2040 datasheet 4.4 (SPI): slave mode SCK at most clk_peri / 12", ["pages"], "sck_hz")
    if a is not None:
        cls, want_txt = None, None
        if role == "controller":
            cls = ["spi=mosi-data"]
            want_txt = ["%02X" % b for r in res for b in bytes.fromhex(r["sent"])]
        peer.attach_capture(ev, a, cls, want_txt)
    peer.save_transcript(ev, lines)
    ev.save(result={"go": go, "role": role, "seed": seed}, pages=res)
    return 0 if go else 1


def main(argv=None, link=None, out=None, lines=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.spi_rp2040", description=__doc__.split("\n")[0])
    p.add_argument("role", choices=("controller", "device"), help="the part Chronium plays")
    devbus.common_args(p)
    p.add_argument("--rates", default=",".join(map(str, RATES_KHZ)),
                   help="controller role: SCK rates in kHz (default 250,1000,3125)")
    p.add_argument("--pages", type=int, default=3, help="256-byte pages per rate (default 3)")
    p.add_argument("--seed", type=int, help="data seed (default: random, printed)")
    p.add_argument("--page-timeout", type=float, default=15.0,
                   help="seconds to wait for the Pico's printout (spi_master prints every 10 s)")
    peer.add_args(p, "spi_slave")
    a = p.parse_args(argv)
    if a.role == "device":                         # the other stock example, unless overridden
        d, m = peer.PEERS["spi_slave"], peer.PEERS["spi_master"]
        if a.peer_fw == d["fw"]:
            a.peer_fw, a.peer_fw_url, a.peer_fw_version = m["fw"], m["url"], m["version"]
    if lines is None:
        lines = peer.SerialLines(peer.find_port(a.peer_port))
    lk = devbus.connect(a, link)
    rates = [float(x) for x in a.rates.split(",") if x]
    try:
        return run(lk, out, argv if argv is not None else sys.argv[1:], a, a.role, rates, a.pages,
                   a.seed, lines, a.out, a.bit, a.page_timeout)
    finally:
        getattr(lines, "close", lambda: None)()


if __name__ == "__main__":
    sys.exit(main())
