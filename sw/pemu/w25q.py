"""A Winbond W25Q SPI NOR flash through Chronium on the Basys 3.

    cd sw
    python3 -m pemu.w25q                        # the whole test, one power cycle prompt
    python3 -m pemu.w25q --addr 0x10000 --seed 7 --fast-khz 12500

Wiring (docs/real-devices.md): JA1 = CLK (pin 0), JA2 = DI (pin 1),
JA3 = DO (pin 2), JA4 = /CS (pin 3), JA6 3.3 V to VCC (and /WP, /HOLD if the
module brings them out), JA5 GND.

Steps (Winbond W25Q64JV datasheet command table):
  1. 0xAB release from power-down (and its device ID), 0x9F JEDEC ID
     (EF 40 16 = W25Q32, EF 40 17 = W25Q64, EF 40 18 = W25Q128), 0x4B
     unique ID, 0x05 status register 1;
  2. 0x03 read of the 256-byte page at --addr, as found;
  3. 0x06 write enable, 0x20 erase of its 4 KB sector, 0x05 until BUSY
     clears; read: all 0xFF;
  4. 0x06, 0x02 page program with 256 seeded random bytes (seed printed),
     0x05 until BUSY clears; read back at --khz and at --fast-khz;
  5. the owner pulls the flash's VCC wire for 2 s (prompt), and the page is
     read again at both rates.

Exit status 0 = GO (JEDEC ID read, the page exact at both rates after the
power cycle), 1 = NO-GO. ERASES THE 4 KB SECTOR AT --addr.
"""

import argparse
import random
import sys
import time

from . import devbus

MANUFACTURERS = {0xEF: "Winbond", 0xC8: "GigaDevice"}
WINBOND_PARTS = {(0x40, 0x16): "W25Q32", (0x40, 0x17): "W25Q64", (0x40, 0x18): "W25Q128"}
PAGE = 256
BUSY, WEL = 0x01, 0x02
PROTECT = 0x1C                 # BP0-2 in status register 1


class Flash:
    def __init__(self, spi):
        self.spi = spi
        self.busy_polls = []   # polls with BUSY set, per wait

    def cmd(self, op, addr=None, data=b"", n=0):
        tx = bytes([op]) + (addr.to_bytes(3, "big") if addr is not None else b"") + bytes(data)
        return self.spi.xfer(tx + bytes(n))[len(tx):]

    def release(self):
        return self.cmd(0xAB, None, bytes(3), 1)[0]

    def jedec(self):
        return self.cmd(0x9F, n=3)

    def unique_id(self):
        return self.cmd(0x4B, None, bytes(4), 8)

    def status(self):
        return self.cmd(0x05, n=1)[0]

    def read(self, addr, n=PAGE):
        return self.cmd(0x03, addr, n=n)

    def write_enable(self):
        self.cmd(0x06)
        st = self.status()
        if not st & WEL:
            raise devbus.BusError(f"write enable did not set WEL (status {st:#04x})")
        return st

    def wait(self, what, timeout=3.0, max_polls=100_000):
        t0, polls = time.monotonic(), 0
        while True:
            st = self.status()
            if not st & BUSY:
                self.busy_polls.append((what, polls))
                return st
            polls += 1
            if time.monotonic() - t0 > timeout or polls > max_polls:
                raise devbus.BusError(f"{what}: still BUSY after {timeout} s")

    def erase_sector(self, addr):
        self.write_enable()
        self.cmd(0x20, addr & ~0xFFF)
        return self.wait("sector erase")

    def program_page(self, addr, data):
        self.write_enable()
        self.cmd(0x02, addr, data)
        return self.wait("page program")


def describe(jid):
    mfr = MANUFACTURERS.get(jid[0], "unknown manufacturer")
    part = WINBOND_PARTS.get((jid[1], jid[2])) if jid[0] == 0xEF else None
    size = (1 << jid[2]) if 0x10 <= jid[2] <= 0x20 else None
    return mfr, part, size


def pattern(seed, n=PAGE):
    return bytes(random.Random(seed).getrandbits(8) for _ in range(n))


def run(link, out, argv=None, addr=0, seed=None, khz=1000, fast_khz=6250, power_cycle=True,
        wait=input, out_dir=None, bitstream=None):
    ev = devbus.Evidence("w25q", out, argv, out_dir, bitstream,
                         "W25Q SPI flash erased, programmed and read back by Chronium on the Basys 3",
                         "W25Q flash module on Pmod JA1-JA4 (CLK, DI, DO, /CS), 3.3 V; no logic analyser")
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    spi = devbus.Spi(chip, khz, hz)
    flash = Flash(spi)
    seed = random.randrange(1 << 32) if seed is None else seed
    addr &= ~(PAGE - 1)
    data = pattern(seed)
    res = {"go": False, "seed": seed, "addr": addr, "pattern": data.hex()}
    ev.log(f"Chronium SPI master, mode 0: CLK JA1, DI JA2, DO JA3, /CS JA4; "
           f"SCK {spi.sck_hz / 1e6:.3f} MHz")
    try:
        dev_id = flash.release()
        jid = flash.jedec()
        mfr, part, size = describe(jid)
        res.update(device_id=dev_id, jedec=jid.hex(), manufacturer=mfr, part=part, size=size)
        ev.log(f"0xAB device ID {dev_id:#04x}; 0x9F JEDEC ID {jid.hex(' ').upper()} = {mfr}"
               + (f" {part}" if part else "") + (f", {size >> 20} MiB" if size else ""))
        if jid in (b"\x00\x00\x00", b"\xff\xff\xff"):
            ev.log("NO-GO: no answer (ID all 0 or all 1). Check CLK/DI/DO/CS, 3.3 V, /WP, /HOLD.")
            ev.save(result=res)
            return 1
        uid = flash.unique_id()
        st = flash.status()
        res.update(unique_id=uid.hex(), status1=st)
        ev.log(f"0x4B unique ID {uid.hex().upper()}; status register 1 {st:#04x}")
        if st & PROTECT:
            ev.log(f"note: block protect bits set ({st:#04x}): erase and program will be refused")
        before = flash.read(addr)
        res["page_before"] = before.hex()
        ev.log(f"page {addr:#08x} as found: {before[:16].hex(' ')} ... "
               f"({'all 0xFF' if before == bytes([0xFF]) * PAGE else 'data'})")
        flash.erase_sector(addr)
        erased = flash.read(addr)
        res["erased_ok"] = erased == bytes([0xFF]) * PAGE
        ev.log(f"0x20 sector erase {addr & ~0xFFF:#08x}: BUSY seen for {flash.busy_polls[-1][1]} "
               f"status polls; page reads {'all 0xFF' if res['erased_ok'] else 'NOT erased'}")
        flash.program_page(addr, data)
        ev.log(f"0x02 page program, seed {seed}: BUSY seen for {flash.busy_polls[-1][1]} polls")
        rates = [khz] + ([fast_khz] if fast_khz and fast_khz != khz else [])

        def read_all(label):
            out_ = {}
            for r in rates:
                spi.set_speed(r, hz)
                got = flash.read(addr)
                bad = sum(a != b for a, b in zip(got, data))
                out_[f"{spi.sck_hz / 1e6:.3f} MHz"] = {"bad_bytes": bad, "page": got.hex(),
                                                       "sck_hz": spi.sck_hz}
                ev.log(f"{label}: read back at SCK {spi.sck_hz / 1e6:.3f} MHz: "
                       + ("exact (256 of 256)" if not bad else f"{bad} of 256 bytes wrong"))
            spi.set_speed(khz, hz)
            return out_
        res["readback"] = read_all("after program")
        if power_cycle:
            ev.log("Now pull the flash's VCC wire for 2 s, put it back, then press Enter.")
            wait()
            flash.release()
            res["readback_after_power_cycle"] = read_all("after power cycle")
        last = res.get("readback_after_power_cycle", res["readback"])
        res["busy_polls"] = flash.busy_polls
        res["go"] = res["erased_ok"] and all(v["bad_bytes"] == 0 for v in last.values()) \
            and power_cycle and len(last) == len(rates)
        ev.log(("GO" if res["go"] else "NO-GO") + f": JEDEC {jid.hex().upper()}, page "
               + ("exact" if all(v["bad_bytes"] == 0 for v in last.values()) else "wrong")
               + f" at {len(rates)} SCK rates" + (" after a power cycle" if power_cycle else
                                                  " (no power cycle: not a full GO)"))
        key = "readback_after_power_cycle" if power_cycle else "readback"
        ev.limit("wrong bytes in the page read back" + (" after the power cycle" if power_cycle else ""),
                 0, 0, "", "the GO rule: the page exact (docs/real-devices.md)", ["result", key], "bad_bytes")
        ev.limit("sector erased (page all 0xFF)", 1, 1, "", "0x20 sector erase sets every bit",
                 ["result", "erased_ok"])
        ev.limit("SCK for 0x03 Read Data (set by the program, not measured on the wire)", None, 50e6, "Hz",
                 "Winbond W25Q64JV datasheet: fR, clock for the 0x03 read, 50 MHz",
                 ["result", key], "sck_hz")
        ev.save(result=res, sck_hz=spi.sck_hz)
        return 0 if res["go"] else 1
    except devbus.BusError as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result=dict(res, error=str(e)))
        return 1


def main(argv=None, link=None, out=None, wait=input):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.w25q", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--addr", type=lambda s: int(s, 0), default=0,
                   help="page address (its 4 KB sector is erased; default 0)")
    p.add_argument("--seed", type=int, help="pattern seed (default: random, printed)")
    p.add_argument("--khz", type=float, default=1000, help="first SCK rate (default 1000)")
    p.add_argument("--fast-khz", type=float, default=6250, help="second SCK rate (default 6250)")
    p.add_argument("--no-power-cycle", action="store_true", help="skip the VCC prompt")
    a = p.parse_args(argv)
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a.addr, a.seed, a.khz,
               a.fast_khz, not a.no_power_cycle, wait, a.out, a.bit)


if __name__ == "__main__":
    sys.exit(main())
