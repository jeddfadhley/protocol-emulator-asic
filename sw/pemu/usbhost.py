"""A reference USB low-speed host, stepped once per clock on a D+/D- pair.

It drives the bus like a PC's root port and checks the device's timing:

- J = D+ low, D- high (the device's 1.5 kohm pull-up on D-; the host's
  15 kohm pull-down on D+ is the bench's `pulldown`), K = the opposite,
  SE0 = both low. The host drives push-pull while it sends and releases
  the bus after the J that ends its EOP.
- Its clock is off by a random amount (+-0.25%, the host tolerance), every
  edge moves by a random jitter, its EOP is 1.25-1.5 us of SE0, and every
  gap it chooses (between token and data, before its ACK, between
  transactions, before retrying a NAK) is random within what a host may do.
- Every device packet must start 2 to 6.5 bit times after the host's EOP
  ends (USB 2.0 section 7.1.18; measured on the wires, from the SE0-to-J
  edge to the device's first K), must keep 1.5 Mbit/s +-1.5%, must end with
  1.25-1.5 us of SE0, must decode (SYNC, NRZI, stuffing, PID check, CRC)
  with this file's own decoder, and must never collide with the host. No
  answer within 18 bit times is a timeout.
- It sends keep-alive EOPs (low speed's SOF) every 1 ms frame, and never
  starts a transaction that could cross a frame boundary.
- `linux_enumeration` follows the order of Linux's hub driver for a new
  low-speed device (drivers/usb/core/hub.c, "new scheme"): port reset,
  GET_DESCRIPTOR(device, 64) at address 0, a second port reset,
  SET_ADDRESS, 10 ms, GET_DESCRIPTOR(device, 18), the configuration (9
  bytes, then all of it), string 0 and the product, manufacturer and serial
  strings (255 bytes each), SET_CONFIGURATION. NAKed INs and OUTs are
  retried until the transfer's timeout; a transaction error is retried
  three times, as host controllers do.

All times are in clocks of the 50 MHz bench (20 ns).
"""

import random

from .usb import (PID_ACK, PID_DATA0, PID_DATA1, PID_IN, PID_NAK, PID_OUT, PID_SETUP,
                  PID_STALL, UsbError, check_crc, data_packet, decode_states, handshake, token)
from .usb import J as UJ, K as UK, SE0 as USE0

CLK_NS = 20.0
BIT = 1e9 / 1.5e6 / CLK_NS          # 33.33 clocks per low-speed bit
J, K, SE0, SE1 = "J", "K", "SE0", "SE1"


class Timeout(Exception):
    pass


class Stall(Exception):
    pass


def encode(packet):
    """Bytes after SYNC -> line states, one per bit (SYNC, NRZI, stuffing)."""
    bits = [0, 0, 0, 0, 0, 0, 0, 1]
    for byte in packet:
        bits += [(byte >> i) & 1 for i in range(8)]
    line, level, ones = [], J, 0
    for b in bits:
        for bb in ([b, 0] if b and ones == 5 else [b]):   # a 0 after six 1s
            if bb == 0:
                level, ones = (K if level == J else J), 0
            else:
                ones += 1
            line.append(level)
    return line


def setup_packet(bm, req, value, index, length):
    return bytes([bm, req, value & 255, value >> 8, index & 255, index >> 8,
                  length & 255, length >> 8])


class UsbLsHost:
    """Attach with bench.gpio(host). `script` is a generator method name
    (default: linux_enumeration). When it finishes, `done` is True and
    `result` holds what it returned."""

    def __init__(self, dp, dm, seed=1, addr=5, reset_ms=10.0, recovery_ms=10.0,
                 settle_ms=10.0, ppm=None, jitter_ns=3.0, nak_limit=200_000,
                 script="linux_enumeration", attach_after=None):
        self.dp, self.dm = dp, dm
        self.pulldown = 1 << dp
        self.rng = random.Random(seed)
        self.ppm = self.rng.uniform(-2500, 2500) if ppm is None else ppm
        self.bit = BIT * (1 + self.ppm * 1e-6)
        self.jitter = jitter_ns / CLK_NS
        self.addr, self.nak_limit = addr, nak_limit
        self.reset_clk = int(reset_ms * 50_000)
        self.recovery_clk = int(recovery_ms * 50_000)
        self.settle_clk = int(settle_ms * 50_000)
        self.t = 0                       # clocks stepped so far
        self.next_frame = 50_000         # the next 1 ms frame boundary
        self.drive = None                # what the host drives this clock
        self.prev_drive = None
        self.wire = J
        self.errors, self.log = [], []
        self.turnarounds = []            # (reply PID name, clocks)
        self.cells = set()               # every device line-state length seen
        self.eops = set()                # every device EOP SE0 length seen
        self.counts = {"NAK": 0, "keepalive": 0, "reset": 0}
        self.toggles = {}                # interrupt endpoint -> the DATA PID due next
        self.done, self.result = False, None
        self.attached = False            # the cable is plugged in: see attach()
        self.attach_after = attach_after # or after this many clocks
        self.gen = self._wait_attach(getattr(self, script)())

    def attach(self):
        """Plug the cable in: the script starts (a PC starts enumerating
        when it sees the device's pull-up; the bench has the pull-up from
        the start, so the scenario says when the chip is ready)."""
        self.attached = True

    def _wait_attach(self, script):
        while not self.attached:
            if self.attach_after is not None and self.t >= self.attach_after:
                self.attached = True
            yield None
        return (yield from script)

    # ----- the bench interface -----

    def step(self, wires):
        dp, dm = (wires >> self.dp) & 1, (wires >> self.dm) & 1
        self.wire = {(0, 1): J, (1, 0): K, (0, 0): SE0, (1, 1): SE1}[(dp, dm)]
        if self.prev_drive is not None and self.wire != self.prev_drive:
            self.errors.append(f"t={self.t}: bus contention: host drives {self.prev_drive}, "
                               f"wires show {self.wire}")
        if not self.done:
            try:
                self.drive = next(self.gen)
            except StopIteration as stop:
                self.done, self.result, self.drive = True, stop.value, None
        else:
            self.drive = None
        self.prev_drive = self.drive
        self.t += 1
        low = high = 0
        if self.drive == J:
            low, high = 1 << self.dp, 1 << self.dm
        elif self.drive == K:
            low, high = 1 << self.dm, 1 << self.dp
        elif self.drive == SE0:
            low = 1 << self.dp | 1 << self.dm
        return low, high

    # ----- line level -----

    def _edge(self, t):
        return t + self.rng.uniform(-self.jitter, self.jitter)

    def _play(self, states, eop=True):
        """Drive line states (one per bit) from now, then (eop) 1.25-1.5 us
        of SE0 and one bit of J, then release. Returns the clock at which
        the wires show the J that ends the EOP."""
        t0 = self.t + 1.0
        edges, prev = [], None
        for i, s in enumerate(states):
            if s != prev:
                edges.append((self._edge(t0 + i * self.bit) if i else t0, s))
                prev = s
        end = t0 + len(states) * self.bit
        if eop:
            w = self.rng.uniform(1.25, 1.5) * 50     # SE0 width in clocks
            edges += [(self._edge(end), SE0), (self._edge(end + w), J)]
            end += w + self.bit
        k, cur, t_j = 0, None, None
        while self.t < end:
            while k < len(edges) and edges[k][0] <= self.t:
                cur = edges[k][1]
                k += 1
            prev_wire = self.wire
            yield cur
            if t_j is None and eop and prev_wire == SE0 and self.wire == J:
                t_j = self.t               # the first clock whose wires show J
        return t_j

    def _idle(self, n):
        """Release the bus for n clocks, sending keep-alives on frame starts."""
        end = self.t + n
        while self.t < end:
            if self.t >= self.next_frame:
                yield from self._keepalive()
            else:
                yield None

    def _keepalive(self):
        self.counts["keepalive"] += 1
        self.next_frame += 50_000
        yield from self._play([], eop=True)

    def _gap(self, lo, hi):
        """Idle for a random number of bit times (no frame check)."""
        n = int(self.rng.uniform(lo, hi) * self.bit)
        for _ in range(n):
            yield None

    def _frame_guard(self, need=7_000):
        """Wait for the next frame if a transaction might not fit before it."""
        if self.t + need > self.next_frame:
            while self.t < self.next_frame:
                yield None
            yield from self._keepalive()
            yield from self._gap(2, 6)

    def port_reset(self):
        self.counts["reset"] += 1
        for _ in range(self.reset_clk):
            yield SE0
        self.next_frame = self.t + 50_000
        yield from self._idle(self.recovery_clk)

    def _send(self, packet):
        return (yield from self._play(encode(packet)))

    def _receive(self, t_eop):
        """Listen after the host's packet whose EOP ended (J) at t_eop.
        Returns the device's packet bytes, or raises Timeout."""
        limit = t_eop + 18 * self.bit
        while self.wire != K:
            if self.wire == SE0 and self.t > t_eop + 2:
                self.errors.append(f"t={self.t}: SE0 from the device before its SYNC")
            if self.t > limit:
                raise Timeout()
            yield None
        t_k = self.t                        # the first clock whose wires show K
        gap = t_k - t_eop
        runs, cur, n = [], K, 0
        while True:
            if self.wire == cur:
                n += 1
            else:
                runs.append((cur, n))
                cur, n = self.wire, 1
            if len(runs) >= 1 and runs[-1][0] == SE0 and cur == J and n >= int(self.bit):
                break
            if self.t - t_k > 120 * self.bit:
                self.errors.append(f"t={self.t}: device packet without an EOP")
                raise Timeout()
            yield None
        t_end_j = self.t - n + 1            # the first clock whose wires show J
        se0 = runs[-1][1]
        body = runs[:-1]
        nbits = 0
        states = []
        for s, m in body:
            if s not in (J, K):
                self.errors.append(f"t={self.t}: {s} inside a device packet")
                raise Timeout()
            k = round(m / self.bit)
            self.cells.add(m if k == 1 else m / k)
            if abs(m - k * BIT) > 0.25 * BIT:
                self.errors.append(f"t={self.t}: a {s} of {m} clocks is not a whole number of bits")
            states += [UJ if s == J else UK] * k
            nbits += k
        rate_err = (sum(m for _, m in body) / nbits) / BIT - 1
        if abs(rate_err) > 0.015:
            self.errors.append(f"t={self.t}: device bit rate off by {rate_err:+.2%}")
        self.eops.add(se0)
        if not 1.25 * 50 - 1 <= se0 <= 1.5 * 50 + 1:
            self.errors.append(f"t={self.t}: device EOP SE0 of {se0} clocks")
        try:
            pkt = decode_states(states + [USE0, USE0, UJ])
        except UsbError as exc:
            self.errors.append(f"t={self.t}: {exc}")
            raise Timeout() from None
        if not check_crc(pkt):
            self.errors.append(f"t={self.t}: CRC error in {pkt.hex()}")
            raise Timeout()
        name = {PID_ACK: "ACK", PID_NAK: "NAK", PID_STALL: "STALL", PID_DATA0: "DATA0",
                PID_DATA1: "DATA1"}.get(pkt[0] & 15, f"PID{pkt[0] & 15:x}")
        self.turnarounds.append((name, gap))
        if not 2 * BIT <= gap <= 6.5 * BIT:
            self.errors.append(f"t={self.t}: {name} started {gap} clocks after the EOP "
                               f"({gap / BIT:.2f} bit times; allowed 2-6.5)")
        self.last_eop = t_end_j
        return pkt

    # ----- transactions -----

    def _setup_tx(self, addr, data):
        """SETUP + DATA0; the device must ACK (it may not NAK a SETUP)."""
        for _ in range(3):
            yield from self._frame_guard()
            yield from self._send(token(PID_SETUP, addr, 0))
            yield from self._gap(2, 6)
            t = yield from self._send(data_packet(PID_DATA0, data))
            try:
                pkt = yield from self._receive(t)
            except Timeout:
                self.errors.append(f"t={self.t}: no answer to SETUP")
                yield from self._gap(10, 40)
                continue
            if pkt[0] & 15 != PID_ACK:
                self.errors.append(f"t={self.t}: SETUP answered with {pkt.hex()}")
            return
        raise Timeout("SETUP failed three times")

    def _in_tx(self, addr, want_pid):
        """IN until DATA (ACKed); NAKs are retried. Returns the payload."""
        strikes = naks = 0
        while True:
            yield from self._frame_guard()
            t = yield from self._send(token(PID_IN, addr, 0))
            try:
                pkt = yield from self._receive(t)
            except Timeout:
                strikes += 1
                if strikes == 3:
                    raise
                yield from self._gap(10, 40)
                continue
            pid = pkt[0] & 15
            if pid == PID_NAK:
                naks += 1
                self.counts["NAK"] += 1
                if naks > self.nak_limit:
                    raise Timeout("NAKed for too long")
                yield from self._gap(4, 40)
                continue
            if pid == PID_STALL:
                raise Stall()
            if pid not in (PID_DATA0, PID_DATA1):
                self.errors.append(f"t={self.t}: IN answered with {pkt.hex()}")
                continue
            yield from self._gap(2, 6)       # host turnaround before its ACK
            yield from self._play(encode(handshake(PID_ACK)))
            if pid != want_pid:
                self.errors.append(f"t={self.t}: DATA{int(pid == PID_DATA1)} when "
                                   f"DATA{int(want_pid == PID_DATA1)} was due")
            return bytes(pkt[1:-2])

    def _out_tx(self, addr, pid, payload):
        naks = 0
        while True:
            yield from self._frame_guard()
            yield from self._send(token(PID_OUT, addr, 0))
            yield from self._gap(2, 6)
            t = yield from self._send(data_packet(pid, payload))
            try:
                pkt = yield from self._receive(t)
            except Timeout:
                naks += 1
                if naks == 3:
                    raise
                continue
            if pkt[0] & 15 == PID_NAK:
                self.counts["NAK"] += 1
                yield from self._gap(4, 40)
                continue
            if pkt[0] & 15 == PID_STALL:
                raise Stall()
            if pkt[0] & 15 != PID_ACK:
                self.errors.append(f"t={self.t}: OUT data answered with {pkt.hex()}")
            return

    def control_in(self, addr, setup):
        """A control read: SETUP, IN data (DATA1, DATA0, ...) until a short
        packet or wLength bytes, then the OUT status stage (DATA1, empty)."""
        length = setup[6] | setup[7] << 8
        yield from self._setup_tx(addr, setup)
        data, pid = b"", PID_DATA1
        while len(data) < length:
            yield from self._gap(2, 20)
            chunk = yield from self._in_tx(addr, pid)
            data += chunk
            pid ^= PID_DATA0 ^ PID_DATA1
            if len(chunk) < 8:
                break
        if len(data) > length:
            self.errors.append(f"t={self.t}: {len(data)} bytes for wLength {length}")
        yield from self._gap(2, 20)
        yield from self._out_tx(addr, PID_DATA1, b"")
        self.log.append((setup.hex(), data.hex()))
        return data

    def control_nodata(self, addr, setup):
        """A control write without data: SETUP, then an IN status stage
        that must bring an empty DATA1."""
        yield from self._setup_tx(addr, setup)
        yield from self._gap(2, 20)
        data = yield from self._in_tx(addr, PID_DATA1)
        if data:
            self.errors.append(f"t={self.t}: status stage brought {data.hex()}")
        self.log.append((setup.hex(), ""))

    def control_out(self, addr, setup, data):
        """A control write with a data stage: SETUP, OUT DATA1 with the
        data (at most 8 bytes here), then an IN status stage (empty DATA1)."""
        yield from self._setup_tx(addr, setup)
        yield from self._gap(2, 20)
        yield from self._out_tx(addr, PID_DATA1, data)
        yield from self._gap(2, 20)
        got = yield from self._in_tx(addr, PID_DATA1)
        if got:
            self.errors.append(f"t={self.t}: status stage brought {got.hex()}")
        self.log.append((setup.hex(), data.hex()))

    def interrupt_in(self, addr, endp):
        """One interrupt IN transaction (one try per polling interval).
        Returns the payload, or None for a NAK. DATA with the wrong toggle
        is ACKed and dropped, as the USB spec asks of a host (8.6.4): it is
        a repeat of a packet whose ACK the device did not see."""
        yield from self._frame_guard()
        t = yield from self._send(token(PID_IN, addr, endp))
        try:
            pkt = yield from self._receive(t)
        except Timeout:
            self.errors.append(f"t={self.t}: no answer to IN on endpoint {endp}")
            return None
        pid = pkt[0] & 15
        if pid == PID_NAK:
            self.counts["NAK"] += 1
            return None
        if pid not in (PID_DATA0, PID_DATA1):
            self.errors.append(f"t={self.t}: IN on endpoint {endp} answered with {pkt.hex()}")
            return None
        yield from self._gap(2, 6)
        yield from self._play(encode(handshake(PID_ACK)))
        want = self.toggles.get(endp, PID_DATA0)
        if pid != want:
            self.counts["repeat"] = self.counts.get("repeat", 0) + 1
            return None
        self.toggles[endp] = want ^ PID_DATA0 ^ PID_DATA1
        return bytes(pkt[1:-2])

    def get_descriptor(self, addr, kind, index, length, lang=0):
        return (yield from self.control_in(
            addr, setup_packet(0x80, 6, kind << 8 | index, lang, length)))

    # ----- the scripts -----

    def linux_enumeration(self):
        """Linux's order for a new low-speed device (see the module notes)."""
        out = {}
        yield from self._idle(500)
        yield from self.port_reset()
        for _ in range(3):                                  # GET_MAXPACKET0_TRIES
            try:
                out["device64"] = yield from self.get_descriptor(0, 1, 0, 64)
                break
            except Timeout:
                self.errors.append("GET_DESCRIPTOR(device, 64) failed")
        yield from self.port_reset()
        for _ in range(2):                                  # SET_ADDRESS_TRIES
            try:
                yield from self.control_nodata(0, setup_packet(0, 5, self.addr, 0, 0))
                break
            except Timeout:
                self.errors.append("SET_ADDRESS failed")
        yield from self._idle(self.settle_clk)              # msleep(10)
        a = self.addr
        out["device"] = dev = yield from self.get_descriptor(a, 1, 0, 18)
        out["config9"] = cfg = yield from self.get_descriptor(a, 2, 0, 9)
        total = cfg[2] | cfg[3] << 8 if len(cfg) >= 4 else 9
        out["config"] = yield from self.get_descriptor(a, 2, 0, total)
        out["string0"] = s0 = yield from self.get_descriptor(a, 3, 0, 255)
        lang = s0[2] | s0[3] << 8 if len(s0) >= 4 else 0
        for name, idx in (("product", 15), ("manufacturer", 14), ("serial", 16)):
            if len(dev) == 18 and dev[idx]:
                out[name] = yield from self.get_descriptor(a, 3, dev[idx], 255, lang)
        yield from self.control_nodata(a, setup_packet(0, 9, 1, 0, 0))   # SET_CONFIGURATION 1
        # Unknown request: a device must STALL it
        try:
            yield from self.control_in(a, setup_packet(0xC0, 0x42, 0, 0, 4))
            self.errors.append("a vendor request was not STALLed")
        except Stall:
            out["stalled"] = True
        out["status"] = yield from self.control_in(a, setup_packet(0x80, 0, 0, 0, 2))  # GET_STATUS
        yield from self._idle(1_000)
        return out

    def no_answer(self, packets):
        """Send packets (gap 2-6 bit times); the device must stay silent."""
        yield from self._frame_guard()
        t = None
        for k, p in enumerate(packets):
            if k:
                yield from self._gap(2, 6)
            t = yield from self._send(p)
        try:
            pkt = yield from self._receive(t)
            self.errors.append(f"t={self.t}: answered {pkt.hex()} to {[p.hex() for p in packets]}")
        except Timeout:
            pass
        yield from self._gap(20, 40)

    def robustness(self):
        """Packets a device must ignore, a bus reset in the middle of a
        transfer, and a working request after each."""
        out = {}
        get8 = setup_packet(0x80, 6, 0x100, 0, 8)
        bad = bytearray(data_packet(PID_DATA0, get8))
        bad[3] ^= 0x10                                   # CRC-16 no longer matches
        badtok = bytearray(token(PID_SETUP, 0, 0))
        badtok[2] ^= 0x80                                # CRC-5 no longer matches
        yield from self._idle(500)
        yield from self.port_reset()
        yield from self.no_answer([token(PID_SETUP, 3, 0), data_packet(PID_DATA0, get8)])
        yield from self.no_answer([token(PID_SETUP, 0, 1), data_packet(PID_DATA0, get8)])
        yield from self.no_answer([bytes(badtok), data_packet(PID_DATA0, get8)])
        yield from self.no_answer([token(PID_SETUP, 0, 0), bytes(bad)])
        yield from self.no_answer([token(PID_IN, 0, 2)])
        yield from self.no_answer([data_packet(PID_DATA1, b"\x01")])   # no token before it
        out["first"] = yield from self.control_in(0, get8)
        # SET_ADDRESS, then a bus reset before the next request: address 0 again
        yield from self.control_nodata(0, setup_packet(0, 5, self.addr, 0, 0))
        yield from self._idle(2_000)
        yield from self.no_answer([token(PID_IN, 0, 0)])
        out["moved"] = yield from self.control_in(self.addr, get8)
        yield from self._setup_tx(self.addr, setup_packet(0x80, 6, 0x200, 0, 18))
        yield from self._gap(2, 20)
        out["part"] = yield from self._in_tx(self.addr, PID_DATA1)   # then abandoned
        yield from self.port_reset()
        yield from self.no_answer([token(PID_IN, self.addr, 0)])
        out["after_reset"] = yield from self.control_in(0, get8)
        yield from self._idle(1_000)
        return out

    def hid_keyboard(self):
        """Enumerate a boot keyboard and read its key reports.

        The standard part is linux_enumeration's, with two variations a
        host may use: the first device descriptor read is 8 bytes (enough
        for bMaxPacketSize0), and each string is read with wLength 2 and
        then in full. Then the HID class steps: GET_DESCRIPTOR(HID) and
        GET_DESCRIPTOR(report) at the interface, SET_IDLE(0), SET_PROTOCOL
        (report), SET_REPORT with the LED byte, and an unknown request that
        must STALL. Then endpoint 1 is polled every `poll_ms`; after
        `led_after` reports a second SET_REPORT arrives in the middle of
        the typing. It stops when `want` characters have been pressed and
        every key is released again (or after `max_polls` polls), and
        two more polls must then be NAKed.
        Configure with the attributes poll_ms, want, led_after, max_polls."""
        out = {}
        poll_clk = int(getattr(self, "poll_ms", 1.0) * 50_000)
        want = getattr(self, "want", 1)
        led_after = getattr(self, "led_after", None)
        max_polls = getattr(self, "max_polls", 2_000)
        yield from self._idle(500)
        yield from self.port_reset()
        out["device8"] = yield from self.get_descriptor(0, 1, 0, 8)
        yield from self.port_reset()
        yield from self.control_nodata(0, setup_packet(0, 5, self.addr, 0, 0))
        yield from self._idle(self.settle_clk)
        a = self.addr
        out["device"] = dev = yield from self.get_descriptor(a, 1, 0, 18)
        out["config9"] = cfg = yield from self.get_descriptor(a, 2, 0, 9)
        total = cfg[2] | cfg[3] << 8 if len(cfg) >= 4 else 9
        out["config"] = full = yield from self.get_descriptor(a, 2, 0, total)
        out["string0"] = s0 = yield from self.get_descriptor(a, 3, 0, 255)
        lang = s0[2] | s0[3] << 8 if len(s0) >= 4 else 0
        for name, idx in (("product", 15), ("manufacturer", 14), ("serial", 16)):
            if len(dev) == 18 and dev[idx]:
                head = yield from self.get_descriptor(a, 3, dev[idx], 2, lang)
                n = head[0] if head else 255
                out[name] = yield from self.get_descriptor(a, 3, dev[idx], n, lang)
        yield from self.control_nodata(a, setup_packet(0, 9, 1, 0, 0))   # SET_CONFIGURATION 1
        self.toggles = {}                                              # endpoints start at DATA0
        # the HID descriptor sits after the interface descriptor
        hid = full[18:27] if len(full) >= 27 else b""
        rlen = hid[7] | hid[8] << 8 if len(hid) == 9 else 255
        out["hid"] = yield from self.control_in(a, setup_packet(0x81, 6, 0x2100, 0, 9))
        out["report_desc"] = yield from self.control_in(a, setup_packet(0x81, 6, 0x2200, 0, rlen))
        yield from self.control_nodata(a, setup_packet(0x21, 0x0A, 0, 0, 0))   # SET_IDLE 0
        yield from self.control_nodata(a, setup_packet(0x21, 0x0B, 1, 0, 0))   # SET_PROTOCOL report
        yield from self.control_out(a, setup_packet(0x21, 0x09, 0x0200, 0, 1), b"\x01")
        try:
            yield from self.control_in(a, setup_packet(0xC0, 0x42, 0, 0, 4))
            self.errors.append("a vendor request was not STALLed")
        except Stall:
            out["stalled"] = True
        reports, polls, pressed = [], 0, 0
        last = bytes(8)
        next_poll = self.t
        while polls < max_polls:
            yield from self._idle(max(0, next_poll - self.t))
            next_poll = self.t + poll_clk
            polls += 1
            r = yield from self.interrupt_in(a, 1)
            if r is not None:
                reports.append(r)
                pressed += sum(1 for c in r[2:] if c and c not in last[2:])
                last = r
                if led_after is not None and len(reports) == led_after:
                    yield from self.control_out(a, setup_packet(0x21, 0x09, 0x0200, 0, 1),
                                                b"\x02")
            if pressed >= want and last == bytes(8):
                break
        out["reports"], out["polls"] = reports, polls
        for _ in range(2):                  # nothing more to send: endpoint 1 NAKs
            yield from self._idle(max(0, next_poll - self.t))
            next_poll = self.t + poll_clk
            naks = self.counts["NAK"]
            r = yield from self.interrupt_in(a, 1)
            if r is not None or self.counts["NAK"] != naks + 1:
                self.errors.append(f"t={self.t}: endpoint 1 did not NAK after the text")
        yield from self._idle(1_000)
        return out
