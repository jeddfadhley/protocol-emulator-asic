# Runs sw/xiao/i2c_target.py under real MicroPython (the unix port built from
# the same pinned source as the XIAO firmware; workflow xiao-i2c.yaml) with
# machine.I2CTarget replaced by a stand-in that raises the rp2 port's events
# in its order (ports/rp2/machine_i2c_target.c). Every event is raised with
# the heap locked (micropython.heap_lock), as in the XIAO's hard IRQ: any
# allocation in the handler raises MemoryError and fails this check.
#
#   micropython sw/xiao/check_i2c_target.py sw/xiao/i2c_target.py
# Prints "CHECK PASS" and exits 0, or raises. The check's own names start
# with E_ or are lower case: the device script is exec'd into its globals.

import sys
import micropython

E_AMW, E_AMR, E_RREQ, E_WREQ, E_END_R, E_END_W = 2, 1, 4, 8, 16, 32   # extmod/machine_i2c_target.c


class Irq:
    def __init__(self):
        self.f = 0

    def flags(self):
        return self.f


class FakeTarget:
    IRQ_ADDR_MATCH_READ = E_AMR
    IRQ_ADDR_MATCH_WRITE = E_AMW
    IRQ_READ_REQ = E_RREQ
    IRQ_WRITE_REQ = E_WREQ
    IRQ_END_READ = E_END_R
    IRQ_END_WRITE = E_END_W

    def __init__(self, i2c_id, addr, scl=None, sda=None):
        self.i = Irq()
        self.h = None
        self.rx = bytearray(1)
        self.has_rx = 0
        self.tx = bytearray(1)
        self.args = (i2c_id, addr, scl, sda)

    def irq(self, handler=None, trigger=0, hard=False):
        if handler is not None:
            self.h, self.trigger, self.hard = handler, trigger, hard
        return self.i

    def readinto(self, buf):
        if not self.has_rx:
            return 0
        buf[0] = self.rx[0]
        self.has_rx = 0
        return 1

    def write(self, buf):
        self.tx[0] = buf[0]
        return 1

    def deinit(self):
        pass

    def event(self, flag):
        self.i.f = flag
        micropython.heap_lock()
        try:
            self.h(self)
        finally:
            micropython.heap_unlock()


class Mem32:
    # GPIOn_STATUS of SCL: bit 12 (OEFROMPERI) set while the block holds SCL
    def __init__(self):
        self.hold = 0
        self.addrs = []

    def __getitem__(self, addr):
        if addr != 0x40014018:          # IO_BANK0 GPIO3_STATUS
            raise ValueError
        return 1 << 12 if self.hold else 0


class FakeMachine:
    I2CTarget = FakeTarget
    mem32 = Mem32()

    @staticmethod
    def Pin(n):
        return n


sys.modules["machine"] = FakeMachine
CFG = {"main": False}
with open(sys.argv[1]) as f:
    exec(f.read())

t = start()
assert t.args == (1, 0x50, 3, 6), t.args
assert t.hard and t.trigger == E_AMW | E_AMR | E_RREQ | E_WREQ | E_END_R | E_END_W

data = bytes(range(0x30, 0x40))


def write(reg, payload):
    first = True
    for b in bytes([reg]) + payload:
        t.rx[0] = b
        t.has_rx = 1
        if first:
            t.event(E_AMW)
            first = False
        t.event(E_WREQ)
    t.event(E_END_W)


def read(n):
    out = bytearray(n)
    t.event(E_AMR)
    FakeMachine.mem32.hold = 1          # the block holds SCL for each byte read
    for k in range(n):
        t.event(E_RREQ)
        out[k] = t.tx[0]
    FakeMachine.mem32.hold = 0          # RX_DONE after the NACK: READ_REQ, nothing held
    t.event(E_RREQ)
    t.event(E_END_R)
    return bytes(out)


write(0x10, data)
assert command("DUMP 16 16") == "I2CT MEM 16 " + "".join("%02x" % b for b in data)
write(0x10, b"")                      # pointer only, then a read: 24C02 random read
assert read(16) == data
assert command("STRETCH 300").endswith("300")
assert command("FILL 128 a1b2c3").startswith("I2CT OK")
write(0x80, b"")
assert read(3) == b"\xa1\xb2\xc3"
st = dict(kv.split("=") for kv in command("STATS").split()[2:])
assert st["written_bytes"] == "16" and st["read_bytes"] == "19" and st["stretched"] == "3", st
assert st["nack_requests"] == "2", st
assert int(st["stretch_us_max"]) >= 300, st
assert command("QUIT") is None
print("CHECK PASS", sys.implementation.version, "events with the heap locked: ok")
