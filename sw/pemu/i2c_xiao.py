"""Chronium as I2C controller, a XIAO RP2040's hardware I2C block as the
target (plan: private/drafts/plan-xiao-i2c.md).

    cd sw
    python3 -m pemu.i2c_xiao board               # Basys 3 + XIAO on USB
    python3 -m pemu.i2c_xiao sim                 # the same steps on the model

Chronium runs the unchanged sw/programs/i2c_master.pasm on engine 0 with
SDA = pin 6 (Basys JA9) and SCL = pin 7 (JA10). The XIAO runs
sw/xiao/i2c_target.py under MicroPython v1.29.0: machine.I2CTarget on I2C1,
SDA = D4 (GP6), SCL = D10 (GP3), address 0x50, a 256-byte register file.
The I2C protocol on the XIAO side (ACK/NACK, address match, shifting, clock
stretching) is the RP2040's I2C block; the script only supplies and stores
bytes and adds a chosen delay before each byte read from it.

Steps (each must pass for GO):
1. Scan 0x08-0x77: only 0x50 ACKs (every other address NACKs), and 0x51
   NACKs on its own.
2. For each stretch in --stretch (default 0, 200, 1000 us before each byte
   read from the XIAO): Chronium writes 16 random bytes at 0x10, the XIAO
   reports the same 16 bytes over USB, Chronium reads them back; the XIAO
   gets 16 other random bytes over USB at 0x80 and Chronium reads those.
   Byte-exact, every byte ACKed, the XIAO's counters agree (16 written, 32
   read, 32 stretched), and Chronium's wait never timed out.
3. Stretch against the timeout: the XIAO stretches one read byte by
   --trap-us (default 1000 us). With TIMEOUT = 2x that, the read succeeds;
   with TIMEOUT = half, the WAIT traps (bus-error flag) and Chronium then
   recovers the bus (flush, 9 clocks with SDA released, STOP) and reads
   again. A bisection over TIMEOUT then reports, in Chronium's own ticks,
   how long it waited for SCL (informational, not part of GO).

Every printed line and the raw bus data go into evidence/real-devices/
i2c_xiao-<UTC>/ (run.json, log.txt), as for the other real-device commands
(pemu.devbus). Exit status 0 = GO, 1 = NO-GO.
"""

import argparse
import builtins
import os
import random
import sys
import time

from . import devbus
from .host import EngineConfig, ctrl, setup_writes
from .lab import NOMINAL_HZ, i2c_divider
from .model import (A_CTRL, A_FLAG_CLR, A_FLAGS, A_PIN_CLR, R_FIFO, R_STATUS, engine_base)
from .scenarios import i2c_word, program

HERE = os.path.dirname(os.path.abspath(__file__))
DEVICE_SCRIPT = os.path.join(HERE, "..", "xiao", "i2c_target.py")

SDA_PIN, SCL_PIN = 6, 7                 # Chronium uio[6] = JA9, uio[7] = JA10
XIAO_CFG = {"addr": 0x50, "id": 1, "sda": 6, "scl": 3,    # D4 = GP6, D10 = GP3
            "hold_check": True}
ADDRESS = 0x50
WRONG = 0x51
BUS_ERR = devbus.BUS_ERR
TIMED_OUT = 1 << 12
N_BYTES = 16
REG_W, REG_R = 0x10, 0x80
IDLE_SLEEP = 1e-4                       # host wait between idle polls (model time in sim)
IDLE_LIMIT = 3000                       # idle polls before "no answer"


class BusTimeout(devbus.BusError):
    """The WAIT on SCL trapped: SCL stayed low longer than TIMEOUT."""


# ---------------------------------------------------------------- Chronium side

class Bus:
    """i2c_master on engine 0, SDA = pin 6, SCL = pin 7, open drain."""

    def __init__(self, chip, khz=100, hz=NOMINAL_HZ, timeout_us=3000, sleep=time.sleep):
        self.chip, self.hz, self.sleep = chip, hz, sleep
        self.div, self.scl_hz = i2c_divider(khz, hz)
        self.tick_us = (self.div + 1) / hz * 1e6
        self.log = []
        self.setup(self.ticks(timeout_us))

    def ticks(self, us):
        return max(1, min(0xFFFF, round(us / self.tick_us)))

    def setup(self, timeout_ticks):
        c = self.chip
        self.timeout_ticks = timeout_ticks
        cfg = EngineConfig(clkdiv=self.div, out_base=SDA_PIN, set_base=SDA_PIN, set_count=1,
                           side_base=SCL_PIN, in_base=SDA_PIN, timeout=timeout_ticks)
        c.write(A_CTRL, 0)
        c.write(A_CTRL, ctrl(flush=1))
        c.write(A_PIN_CLR, 1 << SDA_PIN | 1 << SCL_PIN)   # open drain: PIN_OUT stays 0
        for a, v in setup_writes(0, program("i2c_master"), 0, cfg):
            c.write(a, v)
        c.write(engine_base(0) + R_STATUS, 7 << 12)        # clear the sticky bits
        c.write(A_FLAG_CLR, BUS_ERR)
        c.write(A_CTRL, ctrl(enable=1, restart=1))

    def status(self):
        return self.chip.read(engine_base(0) + R_STATUS)

    def exchange(self, words):
        """Push words (at most 4 ahead of the results read) and return one
        RX word per TX word; BusTimeout as soon as the bus-error flag rises."""
        c, base = self.chip, engine_base(0)
        res, i, idle = [], 0, 0
        while len(res) < len(words):
            st = c.read(base + R_STATUS)
            rx, tx = (st >> 8) & 7, (st >> 5) & 7
            progress = False
            if rx:
                got = c.read(base + R_FIFO, rx)
                res += [got] if rx == 1 else got
                progress = True
            room = min(4 - tx, 4 - (i - len(res)), len(words) - i)
            if room > 0:
                c.write(base + R_FIFO, *words[i:i + room])
                i += room
                progress = True
            if progress:
                idle = 0
                continue
            if c.read(A_FLAGS) & BUS_ERR:
                self.log.append({"words": list(words), "results": res, "error": "timeout"})
                raise BusTimeout(f"SCL held low past TIMEOUT ({self.timeout_ticks} ticks) "
                                 f"after {len(res)} of {len(words)} words")
            idle += 1
            if idle > IDLE_LIMIT:
                self.log.append({"words": list(words), "results": res, "error": "no answer"})
                raise devbus.BusError(f"no answer from the engine: {len(res)} of {len(words)}")
            self.sleep(IDLE_SLEEP)
        if c.read(A_FLAGS) & BUS_ERR:
            raise BusTimeout("bus-error flag set after the transfer")
        self.log.append({"words": list(words), "results": res})
        return res

    def recover(self, wait_s):
        """After a trap: let the target finish stretching, flush, restart,
        clock 9 bits with SDA released and send STOP."""
        self.sleep(wait_s)
        self.setup(self.timeout_ticks)
        return self.exchange([i2c_word(0xFF, stop=True)])

    def probe(self, addr):
        return self.exchange([i2c_word(addr << 1, start=True, stop=True)])[0] & 1 == 0

    def write(self, addr, reg, data):
        data = bytes(data)
        words = [i2c_word(addr << 1, start=True), i2c_word(reg, stop=not data)]
        words += [i2c_word(b, stop=(k == len(data) - 1)) for k, b in enumerate(data)]
        res = self.exchange(words)
        return [r & 1 for r in res]                         # 0 = ACK

    def read(self, addr, reg, n):
        words = [i2c_word(addr << 1, start=True), i2c_word(reg),
                 i2c_word(addr << 1 | 1, start=True)]
        words += [i2c_word(0xFF, ack=(k < n - 1), stop=(k == n - 1)) for k in range(n)]
        res = self.exchange(words)
        return bytes((r >> 1) & 0xFF for r in res[3:]), [r & 1 for r in res[:3]]


# ---------------------------------------------------------------- XIAO side

def device_script(cfg):
    with open(DEVICE_SCRIPT) as f:
        return "CFG = " + repr(cfg) + "\n" + f.read()


class XiaoBase:
    """Commands to sw/xiao/i2c_target.py; `_cmd` gives one reply line."""

    def _ok(self, line, kind):
        r = self._cmd(line)
        p = r.split()
        if len(p) < 2 or p[0] != "I2CT" or p[1] != kind:
            raise RuntimeError(f"XIAO: {line!r} -> {r!r}")
        return p

    def stretch(self, us):
        self._ok(f"STRETCH {int(us)}", "OK")

    def fill(self, reg, data):
        self._ok(f"FILL {reg} {bytes(data).hex()}", "OK")

    def dump(self, reg, n):
        p = self._ok(f"DUMP {reg} {n}", "MEM")
        return bytes.fromhex(p[3]) if len(p) > 3 else b""

    def stats(self):
        p = self._ok("STATS", "STATS")
        return {k: int(v) for k, v in (kv.split("=") for kv in p[2:])}

    def zero(self):
        self._ok("ZERO", "OK")


class RawRepl:
    """MicroPython's raw REPL on the XIAO's USB serial port (mpremote's
    protocol): start a script, then write lines to its stdin and read its
    stdout."""

    def __init__(self, port, script, ser=None):
        if ser is None:
            import serial
            ser = serial.Serial(port, 115200, timeout=10)
        self.ser = ser
        ser.write(b"\r\x03\x03")                  # stop whatever runs
        time.sleep(0.2)
        ser.reset_input_buffer()
        ser.write(b"\r\x01")                       # raw REPL
        self._until(b"raw REPL; CTRL-B to exit\r\n>")
        data = script.encode()
        for i in range(0, len(data), 256):          # mpremote's pacing
            ser.write(data[i:i + 256])
            time.sleep(0.01)
        ser.write(b"\x04")
        self._until(b"OK")
        self.buf = b""
        self.other = []                             # lines that are not I2CT replies

    def _until(self, token, timeout=10):
        got, t0 = b"", time.monotonic()
        while not got.endswith(token):
            c = self.ser.read(1)
            if not c and time.monotonic() - t0 > timeout:
                raise RuntimeError(f"XIAO raw REPL: no {token!r} (got {got[-80:]!r})")
            got += c
        return got

    def line(self, timeout=10):
        t0 = time.monotonic()
        while True:
            nl, eot = self.buf.find(b"\n"), self.buf.find(b"\x04")
            if nl >= 0 and (eot < 0 or nl < eot):
                break
            if eot >= 0:                            # the script ended
                text, _, err = self.buf.partition(b"\x04")
                raise RuntimeError("XIAO script ended: "
                                   + (text + err).decode(errors="replace").strip("\x04>\r\n "))
            c = self.ser.read(max(1, getattr(self.ser, "in_waiting", 0) or 1))
            if c:
                self.buf += c
            elif time.monotonic() - t0 > timeout:
                raise RuntimeError(f"XIAO: no reply (got {self.buf[-120:]!r})")
        line, _, self.buf = self.buf.partition(b"\n")
        return line.decode(errors="replace").rstrip("\r")

    def reply(self):
        while True:
            s = self.line()
            if s.startswith("I2CT "):
                return s
            self.other.append(s)

    def write_line(self, text):
        self.ser.write(text.encode() + b"\n")

    def close(self):
        try:
            self.ser.write(b"\r\x02")             # back to the friendly REPL
            self.ser.close()
        except Exception:
            pass


class XiaoBoard(XiaoBase):
    def __init__(self, port, ser=None, cfg=None):
        self.cfg = cfg or XIAO_CFG
        self.script = device_script(self.cfg)
        self.repl = RawRepl(port, self.script, ser)
        self.hello = self.repl.reply()
        if not self.hello.startswith("I2CT HELLO"):
            raise RuntimeError(f"XIAO: {self.hello!r}")

    def _cmd(self, line):
        self.repl.write_line(line)
        return self.repl.reply()

    def close(self):
        try:
            self.repl.write_line("QUIT")
            bye = self.repl.reply()
        except RuntimeError as e:
            bye = str(e)
        self.repl.close()
        return bye


# ---------------------------------------------------------------- sim: the XIAO on the model

class _Irq:
    def __init__(self):
        self.f = 0

    def flags(self):
        return self.f


class FakeI2CTarget:
    """What sw/xiao/i2c_target.py sees of machine.I2CTarget, driven by the
    bit-level Rp2040Target below."""
    IRQ_ADDR_MATCH_READ, IRQ_ADDR_MATCH_WRITE = 1, 2       # extmod/machine_i2c_target.c
    IRQ_READ_REQ, IRQ_WRITE_REQ, IRQ_END_READ, IRQ_END_WRITE = 4, 8, 16, 32

    def __init__(self, i2c_id, addr, scl=None, sda=None):
        self.addr, self._irq, self.handler = addr, _Irq(), None
        self.rx = None            # byte the controller wrote (WRITE_REQ)
        self.tx = None            # byte the script gave for READ_REQ

    def irq(self, handler=None, trigger=0, hard=False):
        if handler is not None:
            self.handler, self.trigger = handler, trigger
        return self._irq

    def event(self, flag):
        if self.handler and flag & self.trigger:
            self._irq.f = flag
            self.handler(self)

    def readinto(self, buf):
        if self.rx is None:
            return 0
        buf[0], self.rx = self.rx, None
        return 1

    def write(self, buf):
        self.tx = buf[0]
        return 1

    def deinit(self):
        pass


class FakeTime:
    """time for the script: model time, and sleep_us adds to the stretch."""

    def __init__(self, now_us):
        self.now_us, self.slept = now_us, 0

    def ticks_us(self):
        return int(self.now_us() + self.slept)

    def sleep_us(self, us):
        self.slept += us

    def ticks_diff(self, a, b):
        return a - b


class FakePin:
    def __init__(self, n, *a, **k):
        self.n = n


class FakeMem32:
    """machine.mem32 for the script: only GPIOn_STATUS of SCL is read; its
    OEFROMPERI bit says whether the target block is pulling SCL low."""

    def __init__(self):
        self.holding = False

    def __getitem__(self, addr):
        return 1 << 12 if self.holding else 0


def load_device(now_us, cfg=None):
    """Run sw/xiao/i2c_target.py (the exact text sent to the XIAO, with
    main off) under CPython with machine and time replaced."""
    fake_time = FakeTime(now_us)
    fake_machine = type(sys)("machine")
    fake_machine.I2CTarget, fake_machine.Pin = FakeI2CTarget, FakePin
    fake_machine.mem32 = fake_time.mem32 = FakeMem32()
    fakes = {"machine": fake_machine, "time": fake_time}
    real_import = builtins.__import__

    def imp(name, *a, **k):
        return fakes[name] if name in fakes else real_import(name, *a, **k)
    ns = {"__builtins__": dict(vars(builtins), __import__=imp), "__name__": "i2c_target"}
    exec(compile(device_script(dict(cfg or XIAO_CFG, main=False)), DEVICE_SCRIPT, "exec"), ns)
    return ns, fake_time


class Rp2040Target:
    """Bit-level stand-in for the RP2040's I2C block in target mode, as
    MicroPython's rp2 port reports it (ports/rp2/machine_i2c_target.c):
    ADDR_MATCH_WRITE then WRITE_REQ when the first data byte arrives,
    ADDR_MATCH_READ then READ_REQ when a read starts, READ_REQ after each
    byte the controller ACKs, END_WRITE/END_READ at a STOP or a new START,
    and one more READ_REQ when the controller NACKs (RX_DONE), with SCL not
    held; the byte the script writes then is dropped (the block flushes it).
    SCL is held low from the fall after the ACK until the script has
    written the byte (its sleep_us plus `latency_us`). Wrong address: NACK.
    step() returns the pins it pulls low."""

    def __init__(self, sda, scl, target, fake_time, address=0x50, latency_us=8, hz=50e6):
        self.sda, self.scl, self.t, self.time = sda, scl, target, fake_time
        self.address, self.latency, self.hz = address, latency_us, hz
        self.prev_sda = self.prev_scl = 1
        self.state, self.txn = "idle", None
        self.drive_sda, self.stretching = 0, 0
        self.nbit = self.shift = 0
        self.stretches = []                 # clocks of each stretch

    def step(self, wires):
        sda, scl = wires >> self.sda & 1, wires >> self.scl & 1
        if scl and self.prev_scl and self.prev_sda and not sda:
            self._end()
            self.state, self.nbit, self.shift, self.drive_sda = "addr", 0, 0, 0
        elif scl and self.prev_scl and not self.prev_sda and sda:
            self._end()
            self.state, self.drive_sda = "idle", 0
        elif scl and not self.prev_scl:
            self._rising(sda)
        elif not scl and self.prev_scl:
            self._falling()
        self.prev_sda, self.prev_scl = sda, scl
        hold = self.stretching > 0
        if hold:
            self.stretching -= 1
        return self.drive_sda << self.sda | hold << self.scl

    def _end(self):
        if self.txn == "write-empty":
            self.t.event(self.t.IRQ_ADDR_MATCH_WRITE)
            self.t.event(self.t.IRQ_END_WRITE)
        elif self.txn == "write":
            self.t.event(self.t.IRQ_END_WRITE)
        elif self.txn == "read":
            self.t.event(self.t.IRQ_END_READ)
        self.txn = None

    def _rising(self, sda):
        if self.state in ("addr", "write", "read"):
            if self.nbit < 8:
                self.shift = (self.shift << 1 | sda) & 0xFF
            elif self.state == "read" and sda:           # controller NACKed: RX_DONE
                self.state = "done"
                self.t.tx = None
                self.t.event(self.t.IRQ_READ_REQ)
                self.t.tx = None                          # flushed at the next read
            self.nbit += 1

    def _request_read(self):
        self.time.slept = 0
        self.t.tx = None
        self.time.mem32.holding = True
        self.t.event(self.t.IRQ_READ_REQ)
        self.time.mem32.holding = False
        if self.t.tx is None:
            raise RuntimeError("the script did not answer READ_REQ")
        self.byte = self.t.tx
        self.stretching = round((self.time.slept + self.latency) * self.hz / 1e6)
        self.stretches.append(self.stretching)
        self.time.slept = 0

    def _falling(self):
        if self.state not in ("addr", "write", "read"):
            self.drive_sda = 0
            return
        if self.nbit == 8:                          # the ACK slot
            if self.state == "addr":
                self.ack = self.shift >> 1 == self.address
                self.rw = self.shift & 1
            elif self.state == "write":
                self.ack = True
                if self.txn == "write-empty":
                    self.txn = "write"
                    self.t.event(self.t.IRQ_ADDR_MATCH_WRITE)
                self.t.rx = self.shift
                self.t.event(self.t.IRQ_WRITE_REQ)
            else:
                self.ack = False
            self.drive_sda = int(self.state != "read" and self.ack)
        elif self.nbit == 9:
            if self.state == "addr":
                if not self.ack:
                    self.state, self.drive_sda = "done", 0
                    return
                if self.rw:
                    self.state, self.txn = "read", "read"
                    self.t.event(self.t.IRQ_ADDR_MATCH_READ)
                else:
                    self.state, self.txn = "write", "write-empty"
            self.nbit = self.shift = 0
            if self.state == "read":
                self._request_read()
            self._drive_read_bit()
        else:
            self._drive_read_bit()

    def _drive_read_bit(self):
        if self.state == "read" and self.nbit < 8:
            self.drive_sda = 1 - (self.byte >> (7 - self.nbit) & 1)
        else:
            self.drive_sda = 0


class XiaoSim(XiaoBase):
    """The device script on the model: commands go to its command() and
    the bus events come from Rp2040Target on the fake bridge's pins."""

    def __init__(self, link, latency_us=8, cfg=None):
        spi = lambda: link.ser.spi                       # noqa: E731 (replaced on reset)
        self.cfg = cfg or XIAO_CFG
        self.ns, self.time = load_device(lambda: spi().cycles / 50.0, self.cfg)
        self.target = self.ns["start"]()
        self.dev = Rp2040Target(SDA_PIN, SCL_PIN, self.target, self.time,
                                address=XIAO_CFG["addr"], latency_us=latency_us)
        link.ser.spi.gpio_devs.append(self.dev)
        self.hello = f"I2CT HELLO (sim) {self.target.addr:#04x}"

    def _cmd(self, line):
        return self.ns["command"](line) or "I2CT BYE"

    def close(self):
        return "I2CT BYE"


def sim_link():
    """A SerialLink to the reference model (the fake bridge of the host tests)."""
    from . import fpga
    sys.path.insert(0, os.path.join(HERE, "..", "tests"))
    import test_fpga_host
    return fpga.SerialLink(ser=test_fpga_host.FakeBridge())


# ---------------------------------------------------------------- the test

def run(link, xiao, out, argv=None, khz=100, stretches=(0, 200, 1000), trap_us=1000,
        timeout_us=3000, seed=1, scan=(0x08, 0x77), bisect=True, out_dir=None, bitstream=None):
    ev = devbus.Evidence("i2c_xiao", out, argv, out_dir, bitstream)
    hold_check = getattr(xiao, "cfg", XIAO_CFG).get("hold_check", True)
    rng = random.Random(seed)
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    sleep = devbus.sleeper(link)
    bus = Bus(chip, khz, hz, timeout_us, sleep)
    ev.log(f"Chronium I2C controller (i2c_master.pasm): SDA pin 6 (JA9), SCL pin 7 (JA10), "
           f"SCL {bus.scl_hz / 1e3:.2f} kHz, 1 tick = {bus.tick_us:.3f} us, "
           f"TIMEOUT {bus.timeout_ticks} ticks")
    ev.log(f"XIAO: {xiao.hello}")
    checks, steps = {}, {}
    try:
        # 1. Address scan and a lone wrong address
        found = [a for a in range(scan[0], scan[1] + 1) if bus.probe(a)]
        wrong_nack = not bus.probe(WRONG)
        checks["scan_only_0x50"] = found == [ADDRESS]
        checks["wrong_address_nack"] = wrong_nack
        ev.log(f"scan {scan[0]:#04x}-{scan[1]:#04x}: ACK from "
               + (" ".join(f"{a:#04x}" for a in found) or "nobody")
               + f"; {WRONG:#04x} alone: {'NACK' if wrong_nack else 'ACK (wrong)'}")
        steps["scan"] = {"found": found, "wrong_nack": wrong_nack}
        if not found:
            ev.log("hint: nobody ACKs. Check JA9 -> D4 (SDA) and JA10 -> D10 (SCL), that the "
                   "XIAO printed its HELLO line, and that the bitstream is loaded.")

        # 2. Write, read back, read the XIAO's own bytes, at each stretch
        steps["stretch"] = []
        for s in stretches:
            xiao.stretch(s)
            xiao.zero()
            a = bytes(rng.randrange(256) for _ in range(N_BYTES))
            b = bytes(rng.randrange(256) for _ in range(N_BYTES))
            acks_w = bus.write(ADDRESS, REG_W, a)
            seen = xiao.dump(REG_W, N_BYTES)
            back, acks_r1 = bus.read(ADDRESS, REG_W, N_BYTES)
            xiao.fill(REG_R, b)
            got, acks_r2 = bus.read(ADDRESS, REG_R, N_BYTES)
            st = xiao.stats()
            timed_out = bool(bus.status() & TIMED_OUT)
            # With the hold check the XIAO counts only bytes read while it held
            # SCL; without it, also the READ_REQ after each NACK (2 reads here).
            reads = (2 * N_BYTES,) if hold_check else (2 * N_BYTES, 2 * N_BYTES + 2)
            ok = {"acks": not any(acks_w + acks_r1 + acks_r2),
                  "xiao_saw_write": seen == a, "readback": back == a, "xiao_bytes": got == b,
                  "xiao_counts": st["written_bytes"] == N_BYTES and st["read_bytes"] in reads
                  and st["stretched"] == (st["read_bytes"] if s else 0),
                  "no_timeout": not timed_out}
            checks[f"stretch_{s}us"] = all(ok.values())
            ev.log(f"stretch {s:5d} us: write {a.hex()} -> XIAO has {seen.hex()}; "
                   f"read back {back.hex()}; XIAO bytes {b.hex()} -> read {got.hex()}; "
                   f"XIAO counted {st['written_bytes']} written, {st['read_bytes']} read, "
                   f"{st['stretched']} stretched (max {st['stretch_us_max']} us), "
                   f"{st['nack_requests']} READ_REQ after a NACK; "
                   f"{'PASS' if all(ok.values()) else 'FAIL ' + str([k for k, v in ok.items() if not v])}")
            steps["stretch"].append({"stretch_us": s, "wrote": a, "xiao_saw": seen, "read_back": back,
                                     "xiao_bytes": b, "read": got, "stats": st, "ok": ok})

        # 3. One stretched byte against Chronium's TIMEOUT
        xiao.stretch(0)
        xiao.fill(0, b"\xa5")
        xiao.stretch(trap_us)

        def one_read(t_us=None, ticks=None):
            bus.setup(ticks if ticks is not None else bus.ticks(t_us))
            # Any stretch still running from the last read (without the hold
            # check, the READ_REQ after its NACK also sleeps) ends first.
            bus.sleep(2 * trap_us / 1e6 + 0.001)
            try:
                got, acks = bus.read(ADDRESS, 0, 1)
                return {"trap": False, "byte": got[0], "acks": acks}
            except BusTimeout:
                bus.recover(2 * trap_us / 1e6 + 0.002)
                return {"trap": True}
        long_ = one_read(2 * trap_us)
        short = one_read(trap_us / 2)
        bus.setup(bus.ticks(timeout_us))
        xiao.stretch(0)
        again, acks = bus.read(ADDRESS, 0, 1)
        checks["stretch_within_timeout"] = not long_["trap"] and long_["byte"] == 0xA5
        checks["trap_past_timeout"] = short["trap"]
        checks["recovered"] = again == b"\xa5" and not any(acks)
        ev.log(f"one byte stretched {trap_us} us: TIMEOUT {2 * trap_us} us -> "
               + ("trap (wrong)" if long_["trap"] else f"read {long_['byte']:#04x}")
               + f"; TIMEOUT {trap_us / 2:g} us -> " + ("trap" if short["trap"] else "no trap (wrong)")
               + f"; after recovery read {again.hex()}")
        steps["trap"] = {"stretch_us": trap_us, "long": long_, "short": short,
                         "recovered_read": again}

        # Bisection: the smallest TIMEOUT (ticks) that does not trap
        if bisect and checks["stretch_within_timeout"] and checks["trap_past_timeout"]:
            xiao.stretch(trap_us)
            lo, hi = bus.ticks(trap_us / 2), bus.ticks(2 * trap_us)   # lo traps, hi does not
            tried = []
            while hi - lo > 1:
                mid = (lo + hi) // 2
                r = one_read(ticks=mid)
                tried.append((mid, r["trap"]))
                lo, hi = (mid, hi) if r["trap"] else (lo, mid)
            xiao.stretch(0)
            bus.setup(bus.ticks(timeout_us))
            st = xiao.stats()
            steps["bisect"] = {"traps_at": lo, "passes_at": hi, "tried": tried,
                               "xiao_stretch_us_max": st["stretch_us_max"]}
            ev.log(f"Chronium's WAIT on SCL: traps at TIMEOUT {lo} ticks, passes at {hi} "
                   f"({hi * bus.tick_us:.0f} us); the XIAO slept {trap_us} us per byte "
                   f"(measured max {st['stretch_us_max']} us) (informational)")
    except (devbus.BusError, RuntimeError) as e:
        ev.log(f"NO-GO: {e}")
        checks["error"] = False
        steps["error"] = str(e)
    finally:
        try:
            xiao.stretch(0)
        except Exception:
            pass
        bye = xiao.close()
    go = all(checks.values()) and len(checks) == 5 + len(stretches)
    ev.log(("GO" if go else "NO-GO") + ": " + ", ".join(f"{k} {'ok' if v else 'FAIL'}"
                                                       for k, v in checks.items()))
    ev.save(result={"go": go, "checks": checks}, steps=steps, i2c_log=bus.log,
            scl_hz=bus.scl_hz, tick_us=bus.tick_us, xiao_hello=xiao.hello, xiao_bye=bye,
            xiao_script=getattr(xiao, "script", None) or device_script(xiao.cfg),
            xiao_cfg=getattr(xiao, "cfg", None),
            xiao_other_lines=getattr(getattr(xiao, "repl", None), "other", None))
    return 0 if go else 1


def main(argv=None, link=None, out=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.i2c_xiao", description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=("board", "sim"))
    devbus.common_args(p)
    p.add_argument("--xiao", help="XIAO serial port (default: the first /dev/cu.usbmodem*)")
    p.add_argument("--khz", type=float, default=100, help="SCL clock (default 100)")
    p.add_argument("--stretch", default="0,200,1000",
                   help="microseconds the XIAO waits before each byte it sends (default 0,200,1000)")
    p.add_argument("--trap-us", type=float, default=1000,
                   help="stretch for the TIMEOUT test (default 1000)")
    p.add_argument("--timeout-us", type=float, default=3000,
                   help="Chronium's TIMEOUT for steps 1-2 (default 3000)")
    p.add_argument("--no-bisect", action="store_true")
    p.add_argument("--no-hold-check", action="store_true",
                   help="the XIAO treats every READ_REQ as a byte read (fallback if its SCL "
                        "hold check misreads; one extra request per read is then accepted)")
    p.add_argument("--scan", default="0x08-0x77", help="address range to scan")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    stretches = [int(s) for s in a.stretch.split(",") if s != ""]
    scan = tuple(int(x, 0) for x in a.scan.split("-"))
    cfg = dict(XIAO_CFG, hold_check=not a.no_hold_check)
    if a.mode == "sim":
        link = link or sim_link()
        xiao = XiaoSim(link, cfg=cfg)
    else:
        link = devbus.connect(a, link)
        from .boardprobe import xiao_port
        xiao = XiaoBoard(xiao_port(a.xiao), cfg=cfg)
    return run(link, xiao, out, argv if argv is not None else sys.argv[1:], a.khz, stretches,
               a.trap_us, a.timeout_us, a.seed, scan, not a.no_bisect, a.out, a.bit)


if __name__ == "__main__":
    sys.exit(main())
