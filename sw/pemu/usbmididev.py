"""A simulated class-compliant USB-MIDI 1.0 keyboard (full speed, 12 Mbit/s)
on a D+/D- pair, at the level of the wires.

It is the test partner of Chronium's USB host firmware (pemu/usbmidi.py). It
is our own model, written from the USB 2.0 and USB-MIDI 1.0 documents; it is
not a real keyboard.

- Wires. J = D+ high, K = D- high, SE0 = both low. The model reads the pair
  twice per 50 MHz clock (the bench's half-clock samples, 10 ns apart), so it
  sees the chip's half-clock (`late`) edges where they are. It drives whole
  clocks: its own edges come from its own bit clock (`ppm` off 12 Mbit/s,
  `jitter_ns` per edge) and land on the next 20 ns step, like a real device
  seen through the chip's input synchronizer.
- Its 1.5 kohm pull-up holds D+ high (J) while nobody drives; the host's
  15 kohm pull-downs are the bench's `pulldown`.
- Receive. Every packet on the wires is split at SOP (J to K) and EOP (SE0,
  then J), turned into bits by the length of each run (NRZI, bit unstuffing),
  and checked: SYNC, PID check bits, CRC-5 for tokens, CRC-16 for data. For
  every host packet it keeps the largest distance of an edge from the
  best-placed ideal 12 Mbit/s grid (`edge_err_ns`), the largest error of the
  time from one edge to the next (`next_edge_err_ns`), the SE0 length, and
  for SOFs the time of the first edge.
- Protocol. A bus reset (SE0 for 2.5 us or more) puts it at address 0,
  unconfigured. Endpoint 0: GET_DESCRIPTOR (device, configuration, strings),
  SET_ADDRESS, SET_CONFIGURATION, GET_STATUS; other requests STALL. The
  configuration is the USB-MIDI 1.0 example (appendix B): an AudioControl
  interface and a MIDIStreaming interface with one bulk OUT and one bulk IN
  endpoint. The bulk IN endpoint NAKs while no key event waits and sends
  4-byte USB-MIDI event packets with DATA0/DATA1 toggling otherwise. The
  toggle and the queue move on only when the host's ACK is seen.
- Replies start `reply` bit times after the host's EOP (SE0 to J on the
  wires): random in 2 to 6.5 by default.
- A host ACK must start within 16 bit times of the device's own EOP, or the
  device keeps the packet and sends it again (the same DATA PID).
- Fussy mode (`fussy=True`): replies alternate between the earliest (2 bit
  times) and the latest (6.5) allowed; the clock is 0.25 % off; every
  `bad_crc_every`-th data packet goes out once with a broken CRC-16 and is
  repeated; every `lose_ack_every`-th good ACK is ignored once, so the same
  packet is sent again with the same DATA PID (the host must drop the
  repeat); endpoint 0 NAKs `ep0_naks` times before each data or status
  packet, and the bulk endpoint NAKs `nak_storm` polls between two events.

All times are in 50 MHz clocks (20 ns) unless a name ends in _ns.
"""

import random

from .usb import (PID_ACK, PID_DATA0, PID_DATA1, PID_IN, PID_NAK, PID_OUT, PID_SETUP, PID_STALL,
                  crc5, crc16, data_packet, handshake)

PID_SOF = 0x5
BIT_NS = 1e9 / 12e6                 # 83.33 ns
BIT_H = BIT_NS / 10.0               # 8.33 half-clock samples
BIT = BIT_NS / 20.0                 # 4.17 clocks
J, K, SE0, SE1 = "J", "K", "SE0", "SE1"

VID, PID_ = 0x1209, 0x0003          # pid.codes test range: for simulation only
STRINGS = ["Chronium project", "Simulated USB-MIDI keyboard", "0001"]


def device_descriptor(mps0=8):
    return bytes([18, 1, 0x10, 0x01, 0, 0, 0, mps0, VID & 255, VID >> 8, PID_ & 255, PID_ >> 8,
                  0x00, 0x01, 1, 2, 3, 1])


def config_descriptor(ep_in=1, ep_out=1, in_type=2):
    """USB-MIDI 1.0 appendix B: AudioControl + MIDIStreaming, 101 bytes."""
    ac = bytes([9, 4, 0, 0, 0, 1, 1, 0, 0,               # interface 0: Audio, AudioControl
                9, 0x24, 1, 0x00, 0x01, 9, 0, 1, 1])     # class-specific AC header
    ms = bytes([9, 4, 1, 0, 2, 1, 3, 0, 0,               # interface 1: Audio, MIDIStreaming
                7, 0x24, 1, 0x00, 0x01, 65, 0,           # MS header, 65 bytes of class data
                6, 0x24, 2, 1, 1, 0,                     # MIDI IN jack 1, embedded
                6, 0x24, 2, 2, 2, 0,                     # MIDI IN jack 2, external
                9, 0x24, 3, 1, 3, 1, 2, 1, 0,            # MIDI OUT jack 3, embedded
                9, 0x24, 3, 2, 4, 1, 1, 1, 0,            # MIDI OUT jack 4, external
                9, 5, ep_out & 15, 2, 64, 0, 0, 0, 0,    # bulk OUT (audio-class 9-byte form)
                5, 0x25, 1, 1, 1,
                9, 5, 0x80 | ep_in, in_type, 64, 0, 0, 0, 0,   # bulk IN: the keys
                5, 0x25, 1, 1, 3])
    total = 9 + len(ac) + len(ms)
    return bytes([9, 2, total & 255, total >> 8, 2, 1, 0, 0x80, 50]) + ac + ms


def string_descriptor(i):
    if i == 0:
        return bytes([4, 3, 0x09, 0x04])
    s = STRINGS[i - 1].encode("utf-16-le")
    return bytes([2 + len(s), 3]) + s


def note_on(note, vel=100, ch=0):
    return bytes([0x09, 0x90 | ch, note, vel])


def note_off(note, ch=0):
    return bytes([0x08, 0x80 | ch, note, 0])


def nrzi(packet):
    """Bytes after SYNC -> line states, one per bit, then the EOP."""
    bits = [0, 0, 0, 0, 0, 0, 0, 1]
    for byte in packet:
        bits += [(byte >> i) & 1 for i in range(8)]
    line, level, ones = [], J, 0
    for b in bits:
        for bb in ([b, 0] if b and ones == 5 else [b]):
            if bb == 0:
                level, ones = (K if level == J else J), 0
            else:
                ones += 1
            line.append(level)
    return line + [SE0, SE0, J]


class PacketError(Exception):
    pass


def decode_runs(runs, bit_h=BIT_H):
    """[(state, length in half-clock samples)] of one packet, SOP to the
    last state before SE0 -> (bytes after SYNC, grid error, next-edge error),
    both in samples. Grid error: half the spread of (edge time - its bit
    number x the bit time) over the packet's edges, i.e. the distance to the
    best-placed ideal grid. Next-edge error: the largest difference between
    the time from one edge to the next and a whole number of bit times."""
    bits, level, t, nb, worst, offs = [], J, 0.0, 0, 0.0, [0.0]
    for s, m in runs:
        if s not in (J, K):
            raise PacketError(f"{s} inside a packet")
        k = max(1, round(m / bit_h))
        bits += [0] + [1] * (k - 1)        # a state change is a 0, each further bit a 1
        level = s
        t += m
        nb += k
        worst = max(worst, abs(m - k * bit_h))
        offs.append(t - nb * bit_h)
    out, ones, i = [], 0, 0
    while i < len(bits):
        b = bits[i]
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 6:
            i += 1
            if i < len(bits) and bits[i] != 0:
                raise PacketError("bit stuffing violation")
            ones = 0
        i += 1
    if out[:8] != [0, 0, 0, 0, 0, 0, 0, 1]:
        raise PacketError(f"bad SYNC {out[:8]}")
    body = out[8:]
    if len(body) % 8:
        raise PacketError(f"{len(body)} bits is not whole bytes")
    data = bytes(sum(body[i + k] << k for k in range(8)) for i in range(0, len(body), 8))
    if not data or (data[0] & 15) != (~data[0] >> 4) & 15:
        raise PacketError("bad PID check bits")
    return data, (max(offs) - min(offs)) / 2, worst


class UsbMidiDevice:
    """Attach with b.gpio(dev) and b.monitor(dev). `events` is a list of
    4-byte USB-MIDI event packets; queue more with `press`."""

    half_clock = True

    def __init__(self, dp, dm, seed=1, fussy=False, ep_in=1, mps0=8, in_type=2, ppm=None,
                 jitter_ns=None, reply=None, bad_crc_every=0, lose_ack_every=0, ep0_naks=0,
                 nak_storm=0, attached=True):
        self.dp, self.dm = dp, dm
        self.pulldown = 1 << dp | 1 << dm
        self.rng = random.Random(seed)
        self.fussy = fussy
        if fussy:
            ppm = 2500.0 if ppm is None else ppm
            bad_crc_every = bad_crc_every or 4
            lose_ack_every = lose_ack_every or 3
            ep0_naks = ep0_naks or 2
            nak_storm = nak_storm or 3
        self.ppm = 0.0 if ppm is None else ppm
        self.jitter_ns = (4.0 if fussy else 2.0) if jitter_ns is None else jitter_ns
        self.bit = BIT * (1 + self.ppm * 1e-6)       # clocks per bit of the device's clock
        self.reply = reply
        self.bad_crc_every, self.lose_ack_every = bad_crc_every, lose_ack_every
        self.ep0_naks, self.nak_storm = ep0_naks, nak_storm
        self.ep_in, self.mps0 = ep_in, mps0
        self.device = device_descriptor(mps0)
        self.config = config_descriptor(ep_in, in_type=in_type)
        self.attached = attached
        # wire watcher
        self.h = 0                        # half-clock samples seen
        self.cur, self.run = J, 0
        self.runs = None                  # the packet being received: [(state, samples)]
        self.sop_h = 0
        self.se0_run = 0
        self.host_eop_h = None            # the sample that first showed the J of the host's last EOP
        self.own_eop_h = 0                # where the J of our own last EOP is on the wires
        self.last_was_mine = False
        # transmit
        self.n = 0                        # clocks stepped
        self.tx_edges = []                # (clock, state or None) still to drive
        self.drive = None
        self.sending = False
        # protocol
        self.events = []                  # 4-byte event packets waiting
        self.bus_reset()
        self.resets = 0
        # what the tests read
        self.errors = []
        self.host_packets = []            # (pid name, bytes)
        self.wire_log = []                # every packet on the wires, host's and ours, in order
        self.sof_h, self.sof_frames = [], []
        self.edge_err_ns = 0.0            # host edges: distance to the ideal grid
        self.next_edge_err_ns = 0.0       # ...and edge-to-next-edge error
        self.host_eop_ns = set()
        self.ack_turnaround = []          # clocks, our EOP's J to the host ACK's first K
        self.host_gaps = []               # clocks between two host packets (EOP J to next K)
        self.reply_delays = []            # clocks, host EOP's J to our first K, on the wires
        self.sent = []                    # event packets the host ACKed, in order
        self.stats = {"NAK": 0, "bad_crc": 0, "lost_ack": 0, "resent": 0, "no_ack": 0,
                      "ep0_nak": 0, "STALL": 0}
        self._data_count = self._ack_count = 0
        self._storm = 0
        self._flip = 0

    # ----- state -----

    def bus_reset(self):
        if getattr(self, "sof_h", None) and self.sof_h[-1] is not None:
            self.sof_h.append(None)       # frames do not continue across a reset
        self.addr, self.new_addr, self.configured = 0, None, 0
        self.token = None                 # the last token for us: (pid, endpoint)
        self.ep0_queue, self.ep0_toggle = [], PID_DATA1
        self.ep0_stall, self.ep0_nak_left = False, 0
        self.in_toggle = PID_DATA0
        self.await_ack = None             # ("ep0" | "midi", deadline in samples)
        self.pending = None               # the event packet sent and not yet ACKed

    def press(self, *packets):
        self.events += [bytes(p) for p in packets]

    # ----- bench interface -----

    def step(self, wires):
        """Once per clock: what the device drives. -> (low, high) masks."""
        self.n += 1
        while self.tx_edges and self.tx_edges[0][0] <= self.n:
            was, self.drive = self.drive, self.tx_edges.pop(0)[1]
            at = 2 * (self.n + 1)         # where this edge is on the wires, in samples
            if self.drive is None:
                self.sending = False
            elif was is None:             # our first K
                self.reply_delays.append((at - self.host_eop_h) / 2)
            elif was == SE0:              # the J that ends our EOP
                self.own_eop_h = at
                if self.await_ack:
                    # the ACK must start within 16 bit times of it (USB 2.0 7.1.19)
                    self.await_ack[1] = at + int(16 * BIT_H)
        dpm, dmm = 1 << self.dp, 1 << self.dm
        if not self.attached:
            return 0, 0
        if self.drive == J:
            return dmm, dpm
        if self.drive == K:
            return dpm, dmm
        if self.drive == SE0:
            return dpm | dmm, 0
        return 0, dpm                      # released: the 1.5 kohm pull-up on D+

    def step2(self, early, wires):
        for w in (early, wires):
            self._sample((w >> self.dp) & 1, (w >> self.dm) & 1)

    # ----- the wires, 10 ns at a time -----

    def _sample(self, dp, dm):
        s = {(1, 0): J, (0, 1): K, (0, 0): SE0, (1, 1): SE1}[(dp, dm)]
        self.h += 1
        if self.await_ack and self.await_ack[1] and self.h > self.await_ack[1] and self.runs is None:
            self.stats["no_ack"] += 1      # no handshake started in time: the packet stays
            self.await_ack = None
        if s == self.cur:
            self.run += 1
            if s == SE0 and self.run == 250 and self.attached:     # 2.5 us of SE0
                self.bus_reset()
                self.resets += 1
                self.runs = None
            return
        prev, n = self.cur, self.run
        self.cur, self.run = s, 1
        if self.runs is None:
            if prev == J and s == K:       # start of packet
                self.runs, self.sop_h = [], self.h
                if self.sending or self.host_eop_h is None:
                    pass
                elif self.last_was_mine:
                    if self.await_ack:
                        self.ack_turnaround.append((self.h - self.own_eop_h) / 2)
                else:
                    self.host_gaps.append((self.h - self.host_eop_h) / 2)
            return
        if prev in (J, K):
            self.runs.append((prev, n))
            if s == SE1:
                self.errors.append(f"h={self.h}: SE1 inside a packet")
            return
        if prev == SE0 and s == J:         # end of packet
            runs, mine = self.runs, self.sending
            self.runs = None
            self.last_was_mine = mine
            if not mine:
                self.host_eop_h = self.h
                self._host_packet(runs, n)
            else:
                self.wire_log.append(self._mine)
            return
        if prev == SE0:
            self.errors.append(f"h={self.h}: {s} after the SE0 of an EOP")
            self.runs = None

    def _host_packet(self, runs, se0):
        self.host_eop_ns.add(se0 * 10)
        try:
            pkt, grid, worst = decode_runs(runs)
        except PacketError as exc:
            self.errors.append(f"h={self.h}: host packet: {exc}")
            return
        self.edge_err_ns = max(self.edge_err_ns, grid * 10.0)
        self.next_edge_err_ns = max(self.next_edge_err_ns, worst * 10.0)
        pid = pkt[0] & 15
        name = {PID_SOF: "SOF", PID_IN: "IN", PID_OUT: "OUT", PID_SETUP: "SETUP", PID_ACK: "ACK",
                PID_DATA0: "DATA0", PID_DATA1: "DATA1"}.get(pid, f"PID{pid:x}")
        self.host_packets.append((name, pkt))
        self.wire_log.append(pkt)
        if pid in (PID_SOF, PID_IN, PID_OUT, PID_SETUP):
            if len(pkt) != 3:
                self.errors.append(f"h={self.h}: {name} token of {len(pkt)} bytes")
                return
            v = pkt[1] | pkt[2] << 8
            if crc5(v & 0x7FF) != v >> 11:
                self.errors.append(f"h={self.h}: {name} with a bad CRC-5")
                return
            if pid == PID_SOF:
                self.sof_h.append(self.sop_h)
                self.sof_frames.append(v & 0x7FF)
                return
            self.token = None
            if not self.attached or (v & 0x7F) != self.addr:
                return
            self._token(pid, (v >> 7) & 15)
        elif pid in (PID_DATA0, PID_DATA1):
            if len(pkt) < 3 or crc16(pkt[1:-2]) != (pkt[-2] | pkt[-1] << 8):
                self.errors.append(f"h={self.h}: host {name} with a bad CRC-16")
                self.token = None
                return
            self._host_data(pid, pkt[1:-2])
        elif pid == PID_ACK:
            self._host_ack()
        else:
            self.errors.append(f"h={self.h}: unexpected host packet {pkt.hex()}")

    # ----- protocol -----

    def _token(self, pid, endp):
        if pid in (PID_SETUP, PID_OUT):
            if endp == 0:
                self.token = (pid, endp)
            return
        # IN
        if endp == 0:
            if self.ep0_stall:
                self.stats["STALL"] += 1
                return self._send(handshake(PID_STALL))
            if not self.ep0_queue:
                self.stats["NAK"] += 1
                return self._send(handshake(PID_NAK))
            if self.ep0_nak_left:
                self.ep0_nak_left -= 1
                self.stats["ep0_nak"] += 1
                return self._send(handshake(PID_NAK))
            self._send(data_packet(self.ep0_toggle, self.ep0_queue[0]), expect="ep0")
        elif endp == self.ep_in and self.configured:
            if self.pending is None:
                if self._storm or not self.events:
                    self._storm = max(0, self._storm - 1)
                    self.stats["NAK"] += 1
                    return self._send(handshake(PID_NAK))
                self.pending = self.events.pop(0)
            else:
                self.stats["resent"] += 1
            pkt = bytearray(data_packet(self.in_toggle, self.pending))
            self._data_count += 1
            if self.bad_crc_every and self._data_count % self.bad_crc_every == 2:
                pkt[2] ^= 0x10             # once: the CRC-16 no longer matches
                self.stats["bad_crc"] += 1
            self._send(bytes(pkt), expect="midi")
        # any other endpoint: no answer

    def _host_data(self, pid, payload):
        tok, self.token = self.token, None
        if tok is None:
            return
        if tok[0] == PID_SETUP:
            if pid != PID_DATA0 or len(payload) != 8:
                self.errors.append(f"h={self.h}: SETUP data {payload.hex()} with PID {pid:x}")
                return
            self._setup(payload)
            self._send(handshake(PID_ACK))
        else:                              # OUT on endpoint 0: the status stage of a read
            if payload:
                self.errors.append(f"h={self.h}: OUT data {payload.hex()} on endpoint 0")
            if self.ep0_nak_left:
                self.ep0_nak_left -= 1
                self.stats["ep0_nak"] += 1
                return self._send(handshake(PID_NAK))
            self.ep0_queue = []
            self._send(handshake(PID_ACK))

    def _setup(self, req):
        bm, r, value, length = req[0], req[1], req[2] | req[3] << 8, req[6] | req[7] << 8
        self.requests = getattr(self, "requests", []) + [bytes(req)]
        self.ep0_stall, self.ep0_toggle, self.new_addr = False, PID_DATA1, None
        self.ep0_nak_left = self.ep0_naks
        data = None
        if bm == 0x80 and r == 6:
            kind, idx = value >> 8, value & 255
            if kind == 1:
                data = self.device
            elif kind == 2:
                data = self.config
            elif kind == 3 and idx <= len(STRINGS):
                data = string_descriptor(idx)
        elif bm == 0x80 and r == 0:
            data = b"\x00\x00"
        elif bm == 0 and r == 5:
            self.new_addr, data, length = value & 0x7F, b"", 0
        elif bm == 0 and r == 9 and value in (0, 1):
            self.configured, data, length = value, b"", 0
            self.in_toggle = PID_DATA0     # SET_CONFIGURATION resets the data toggles
        if data is None:
            self.ep0_stall, self.ep0_queue = True, []
            return
        data = data[:length]
        m = self.mps0
        chunks = [data[i:i + m] for i in range(0, len(data), m)]
        if not chunks or (len(data) < length and len(chunks[-1]) == m):
            chunks.append(b"")             # a short packet ends the data stage
        self.ep0_queue = chunks

    def _host_ack(self):
        what, self.await_ack = self.await_ack, None
        if what is None:
            self.errors.append(f"h={self.h}: ACK from the host with nothing to acknowledge")
            return
        if what[0] == "ep0":
            self.ep0_queue.pop(0)
            self.ep0_toggle ^= PID_DATA0 ^ PID_DATA1
            self.ep0_nak_left = self.ep0_naks if self.ep0_queue else min(1, self.ep0_naks)
            if self.new_addr is not None and not self.ep0_queue:
                self.addr, self.new_addr = self.new_addr, None
        elif what[0] == "midi":
            self._ack_count += 1
            if self.lose_ack_every and self._ack_count % self.lose_ack_every == 1:
                self.stats["lost_ack"] += 1     # as if the ACK was damaged: send it again
                return
            self.sent.append(self.pending)
            self.pending = None
            self.in_toggle ^= PID_DATA0 ^ PID_DATA1
            self._storm = self.nak_storm

    # ----- transmit -----

    def _send(self, packet, expect=None):
        """Drive `packet` so that its first K shows on the wires `reply` bit
        times after the sample that first showed the J of the host's EOP.
        What step() returns in clock n reaches the chip's pins in the
        middle of clock n + 1: sample 2(n + 1). (The benches show the
        device's own edges to monitors half a clock or a clock earlier than
        that, so the device times its own edges from this count and the
        host's edges from the samples.)"""
        if self.reply is not None:
            delay = self.reply
        elif self.fussy:
            self._flip ^= 1
            delay = 2.0 if self._flip else 6.5
        else:
            delay = self.rng.uniform(2.0, 6.5)
        he = self.host_eop_h
        lo, hi = he + 2.0 * BIT_H, he + 6.5 * BIT_H
        n0 = max(self.n + 1, int((he + delay * BIT_H) / 2 - 1 + 0.999999))
        while 2 * (n0 + 1) < lo:           # never before 2 bit times
            n0 += 1
        while 2 * (n0 + 1) > hi and n0 > self.n + 1:
            n0 -= 1
        if not lo <= 2 * (n0 + 1) <= hi:
            self.errors.append(f"n={self.n}: cannot place a reply inside 2-6.5 bit times")
        states = nrzi(packet)
        edges, prev = [], J
        for i, s in enumerate(states):
            if s != prev:
                t = n0 + i * self.bit
                if i:
                    t += self.rng.uniform(-self.jitter_ns, self.jitter_ns) / 20.0
                edges.append((int(t + 0.999999) if i else n0, s))
                prev = s
        edges.append((int(n0 + len(states) * self.bit + 0.999999), None))   # one bit of J, then release
        self.tx_edges = edges
        self.sending, self._mine = True, bytes(packet)
        self.await_ack = [expect, None] if expect else None

    # ----- checks -----

    def sof_periods(self):
        """Clocks between the first edges of consecutive SOFs."""
        return [(b - a) / 2 for a, b in zip(self.sof_h, self.sof_h[1:])
                if a is not None and b is not None]
