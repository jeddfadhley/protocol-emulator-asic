"""I2C and SPI masters for real devices on the Basys 3, plus the evidence
record that every real-device command writes (docs/real-devices.md).

The bus masters run the unchanged firmware (sw/programs/i2c_master.pasm,
spi_master.pasm) on engine 0 and move data through the FIFOs: the host
pushes at most 4 words ahead of the results it has read, so neither FIFO can
fill and nothing waits on the host's timing except the bus clock, which an
I2C or SPI device does not mind (the engine holds SCL low, or SCK low/high,
while it waits).

Pins (Basys 3 Pmod JA, docs/fpga.md): SPI SCK = JA1 (pin 0), MOSI = JA2
(pin 1), MISO = JA3 (pin 2), CS = JA4 (pin 3, a host pin write);
I2C SDA = JA7 (pin 4), SCL = JA8 (pin 5), open drain (PIN_OUT 0, the
program drives the direction).
"""

import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys
import time

from . import fpga
from .host import EngineConfig, ctrl, setup_writes
from .lab import NOMINAL_HZ, i2c_divider, spi_divider
from .model import (A_CTRL, A_FLAG_CLR, A_FLAGS, A_ID, A_PIN_CLR, A_PIN_OE, A_PIN_SET,
                    A_VERSION, R_FIFO, R_STATUS, engine_base)
from .scenarios import CS, MISO, MOSI, SCK, SCL, SDA, i2c_word, program

import pemu_board  # noqa: E402  (sw/board, on sys.path once pemu.fpga is imported)

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
BUS_ERR = 2                  # i2c_master's flag 1: SCL held low past TIMEOUT


class BusError(RuntimeError):
    pass


def open_chip(link):
    """Reset Chronium and check its ID; returns the register driver."""
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    chip.write(A_CTRL, 0)
    return chip


def exchange(chip, words, engine=0, polls=2000, on_stall=None):
    """Push `words` into an engine's TX FIFO and return one RX word per TX
    word, never more than 4 words ahead (so the RX FIFO cannot overflow)."""
    base = engine_base(engine)
    res, i, idle = [], 0, 0
    while len(res) < len(words):
        st = chip.read(base + R_STATUS)
        rx, tx = (st >> 8) & 7, (st >> 5) & 7
        progress = False
        if rx:
            got = chip.read(base + R_FIFO, rx)
            res += [got] if rx == 1 else got
            progress = True
        room = min(4 - tx, 4 - (i - len(res)), len(words) - i)
        if room > 0:
            chip.write(base + R_FIFO, *words[i:i + room])
            i += room
            progress = True
        idle = 0 if progress else idle + 1
        if idle > polls:
            if on_stall:
                on_stall()
            raise BusError(f"no answer from the engine: {len(res)} of {len(words)} words back")
    return res


class I2c:
    """i2c_master on engine 0, SDA = pin 4 (JA7), SCL = pin 5 (JA8)."""

    def __init__(self, chip, khz=100, hz=NOMINAL_HZ, timeout=2000):
        self.chip = chip
        div, self.scl_hz = i2c_divider(khz, hz)
        cfg = EngineConfig(clkdiv=div, out_base=SDA, set_base=SDA, set_count=1, side_base=SCL,
                           in_base=SDA, timeout=timeout)
        chip.write(A_CTRL, 0)
        chip.write(A_PIN_CLR, 1 << SDA | 1 << SCL)      # open drain: PIN_OUT stays 0
        for a, v in setup_writes(0, program("i2c_master"), 0, cfg):
            chip.write(a, v)
        chip.write(A_FLAG_CLR, BUS_ERR)
        chip.write(A_CTRL, ctrl(enable=1, restart=1))
        self.log = []            # (words, results) of every transfer, for the evidence file

    def _stall(self):
        if self.chip.read(A_FLAGS) & BUS_ERR:
            self.chip.write(A_FLAG_CLR, BUS_ERR)
            raise BusError("SCL held low past the timeout: a line stuck low, or no pull-ups")

    def transfer(self, words):
        res = exchange(self.chip, words, on_stall=self._stall)
        self.log.append((list(words), list(res)))
        if self.chip.read(A_FLAGS) & BUS_ERR:
            self.chip.write(A_FLAG_CLR, BUS_ERR)
            raise BusError("bus timeout during the transfer (SCL stuck low?)")
        return res

    def probe(self, addr):
        """START, address + W, STOP: True if a device ACKs."""
        return self.transfer([i2c_word(addr << 1, start=True, stop=True)])[0] & 1 == 0

    def scan(self, lo=0x08, hi=0x77):
        return [a for a in range(lo, hi + 1) if self.probe(a)]

    def write(self, addr, data):
        data = bytes(data)
        words = [i2c_word(addr << 1, start=True)]
        words += [i2c_word(b, stop=(k == len(data) - 1)) for k, b in enumerate(data)]
        res = self.transfer(words)
        if res[0] & 1:
            raise BusError(f"no ACK from address {addr:#04x}")
        if any(r & 1 for r in res[1:]):
            raise BusError(f"address {addr:#04x} did not ACK every byte written")

    def read(self, addr, reg, n):
        """Write the register pointer, repeated START, read n bytes (ACK all
        but the last, then NACK and STOP)."""
        words = [i2c_word(addr << 1, start=True), i2c_word(reg),
                 i2c_word(addr << 1 | 1, start=True)]
        words += [i2c_word(0xFF, ack=(k < n - 1), stop=(k == n - 1)) for k in range(n)]
        res = self.transfer(words)
        if res[0] & 1 or res[2] & 1:
            raise BusError(f"no ACK from address {addr:#04x}")
        if res[1] & 1:
            raise BusError(f"address {addr:#04x} did not ACK register {reg:#04x}")
        return bytes((r >> 1) & 0xFF for r in res[3:])


class Spi:
    """spi_master (mode 0) on engine 0: SCK = pin 0 (JA1), MOSI = pin 1 (JA2),
    MISO = pin 2 (JA3); CS = pin 3 (JA4), driven by the host."""

    def __init__(self, chip, khz=1000, hz=NOMINAL_HZ):
        self.chip = chip
        self.set_speed(khz, hz)

    def set_speed(self, khz, hz=NOMINAL_HZ):
        chip = self.chip
        div, self.sck_hz = spi_divider(khz, hz)
        cfg = EngineConfig(clkdiv=div, out_base=MOSI, in_base=MISO, side_base=SCK,
                           autopull=True, pull_thresh=8, autopush=True, push_thresh=8)
        chip.write(A_CTRL, 0)
        chip.write(A_PIN_SET, 1 << CS)
        chip.write(A_PIN_CLR, 1 << SCK)
        chip.write(A_PIN_OE, 1 << SCK | 1 << MOSI | 1 << CS)
        for a, v in setup_writes(0, program("spi_master"), 0, cfg):
            chip.write(a, v)
        chip.write(A_CTRL, ctrl(enable=1, restart=1))

    def xfer(self, tx):
        """One transaction: CS low, the bytes out (and as many in), CS high."""
        self.chip.write(A_PIN_CLR, 1 << CS)
        try:
            res = exchange(self.chip, [b << 8 for b in bytes(tx)])
        finally:
            self.chip.write(A_PIN_SET, 1 << CS)
        return bytes(r & 0xFF for r in res)


# ---------------------------------------------------------------- evidence

def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True,
                              timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def _public_arg(a):
    """An absolute local path is recorded as <its file name>: no home or temp folders in public evidence
    (the bitstream and firmware are identified by their SHA-256 in run.json)."""
    return f"<{os.path.basename(a)}>" if os.path.isabs(a) else a


class Evidence:
    """The record of one real-device run, written as a witness folder
    (sw/pemu/witness.py; default test/board/<UTC date>-<device>[-n]/):
    run.json (setup, raw bus data, results, verdict), logs/log.txt (every
    printed line, with UTC time), and witness.json with each limit measured
    from run.json, run.txt, ledger.txt, README.md and SHA256SUMS.
    `python3 tools/check_witness.py DIR` re-checks it."""

    def __init__(self, device, out, argv, out_dir=None, bitstream=None, title=None, probe=None):
        self.dir = out_dir or self.default_dir(device)
        self.device = device
        self.title = title or f"{device} on the Basys 3"
        self.probe = probe or "none"
        self.out = out
        self.lines = []
        self.limits = []
        self.notes = []
        self.texts = []          # (rel, text): extra raw files, e.g. logs/peer.txt
        self.captures = []       # dicts for witness.Witness.capture (sigrok .sr files)
        self.files = []          # (src, rel): raw files copied in as they are (e.g. a pcap)
        self.data = {
            "device": device,
            "started_utc": utc_now(),
            "command": "python3 -m pemu." + device + " " + " ".join(_public_arg(a) for a in (argv or [])),
            "commit": _git("rev-parse", "HEAD"),
            "dirty": bool(_git("status", "--porcelain", "--untracked-files=no")),
            "host": {"platform": platform.platform(), "python": sys.version.split()[0]},
            "bitstream": None,
        }
        if bitstream:
            self.data["bitstream"] = {"file": os.path.basename(bitstream),
                                      "sha256": sha256_file(bitstream)}

    @staticmethod
    def default_dir(device):
        day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        base = os.path.join(REPO, "test", "board", f"{day}-{device.replace('_', '-')}")
        d, k = base, 1
        while os.path.exists(d):
            k += 1
            d = f"{base}-{k}"
        return d

    def log(self, msg=""):
        print(msg, file=self.out, flush=True)
        self.lines.append(f"{utc_now()}  {msg}")

    def board(self, link, chip):
        hz = getattr(link, "clock_hz", lambda: None)()
        port = getattr(link, "port", None)
        # The port name is not kept (it can carry a serial number); only its kind.
        kind = None if port is None else "usbserial" if "usbserial" in str(port) else "serial"
        self.data["board"] = {"port": kind, "clock_hz": hz,
                              "chip_id": chip.read(A_ID), "version": chip.read(A_VERSION)}
        warning = fpga.clock_warning(hz)
        if warning:
            self.log(f"warning: {warning}")
        return hz or NOMINAL_HZ

    def limit(self, param, lo, hi, unit, source, path, key=None):
        """A limit on numbers in run.json (path into it; key picks a field of each item)."""
        m = {"kind": "json_values", "file": "run.json", "path": list(path)}
        if key:
            m["key"] = key
        self.limits.append((param, lo, hi, unit, source, m))

    def save(self, **fields):
        from . import witness
        self.data.update(fields)
        self.data["finished_utc"] = utc_now()
        b = self.data.get("board") or {}
        bit = self.data["bitstream"] or {"file": "not given (--bit FILE hashes it)", "sha256": ""}
        w = witness.Witness(
            self.dir, self.title,
            f"`{self.data['command'].strip()}` from `sw/`, {self.data['started_utc']} to "
            f"{self.data['finished_utc']}. run.json holds every raw bus word and value; the limits "
            "below are measured from it.",
            {"date": self.data["started_utc"][:10],
             "board": {"name": "Digilent Basys 3", "clock_hz": b.get("clock_hz"),
                       "chip_id": hex(b["chip_id"]) if b.get("chip_id") is not None else None,
                       "version": b.get("version"), "port": b.get("port")},
             "bitstream": bit,
             "host_tool_commit": f"{self.data['commit']}" + (" (tree not clean)" if self.data["dirty"] else ""),
             "host": self.data["host"], "probe": self.probe},
            ["cd sw", f"git checkout {self.data['commit'] or '?'}", self.data["command"].strip()],
            self.notes)
        w.add_text("run.json", json.dumps(self.data, indent=1, default=_jsonable) + "\n")
        w.add_text("logs/log.txt", "\n".join(self.lines) + "\n")
        for rel, text in self.texts:
            w.add_text(rel, text)
        for src, rel in self.files:
            w.add_file(src, rel)
        for c in self.captures:
            rel = w.add_file(c["src"], "captures/" + os.path.basename(c["src"]))
            w.capture(rel, c["P"], c["A"], c["classes"], c["want"], c.get("warnings", 0),
                      c.get("note", ""), decode=c.get("decode"))
        w.limit("GO (the command's own verdict)", 1, 1, "", "the command's GO rule (docs/real-devices.md)",
                {"kind": "json_values", "file": "run.json", "path": ["result", "go"]})
        for param, lo, hi, unit, source, m in self.limits:
            w.limit(param, lo, hi, unit, source, m)
        verdict = w.finish()
        print(f"witness: {self.dir} ({verdict}); re-check: python3 tools/check_witness.py {self.dir}",
              file=self.out, flush=True)
        return self.dir


def _jsonable(x):
    if isinstance(x, (bytes, bytearray)):
        return x.hex()
    raise TypeError(type(x).__name__)


def common_args(p):
    p.add_argument("--port", default=os.environ.get("PEMU_PORT"),
                   help="Basys 3 serial port (default: auto-detect)")
    p.add_argument("--out", help="witness folder (default: test/board/<UTC date>-<device>)")
    p.add_argument("--bit", help="the loaded .bit file: its SHA-256 goes into the evidence")


def connect(args, link):
    return link if link is not None else fpga.SerialLink(args.port)


def sleeper(link):
    """The link's sleep (the model's time on the test bridge), else time.sleep."""
    return getattr(link, "sleep", time.sleep)
