"""USB low-speed device on Chronium: the host (RP2350) side and the scenario.

The engine program is sw/programs/usb_ls_dev.pasm: it receives, checks and
answers every packet in real time and encodes its own packets. This file is
what the RP2350 does, at its own pace, over the SPI register interface:

- at start: load the program, write the constants to the packet RAM (the
  token check value P for address 0, the handshake words), give the engine
  the MAC unit and start it;
- poll three counters the engine keeps in RAM (good SETUPs, host ACKs of
  our DATA, bus resets) and flag 0 (a SETUP is pending);
- on a SETUP: read its 8 bytes, choose the answer (descriptor bytes in
  8-byte packets, an empty status packet, or STALL), stage the first packet
  in RAM and arm the TX DMA, then clear flag 0. Until then the engine NAKs
  every IN by itself;
- on a host ACK: stage the next packet, with the other DATA PID;
- on SET_ADDRESS: write the new address's P to RAM 2 and set flag 1 before
  staging the status packet. The engine switches address itself when the
  host ACKs that packet, so the RP2350's speed does not matter;
- on a bus reset: forget the transfer (the engine is back at address 0).

A staged packet is RAM words [SYNC | PID << 8, payload bits, payload bytes
two per word, low byte first]: the PID chooses DATA0 or DATA1, the chip
adds NRZI, bit stuffing, the CRC-16 and the EOP.
"""

import os
import random

from .host import EngineConfig, ctrl, ext_writes
from .model import A_CTRL, A_FLAG_CLR, A_FLAG_SET, A_MAC_CTRL, R_STATUS
from .asm import assemble_file
from . import usb
from .usbhost import BIT, UsbLsHost

DM, DP = 6, 7                    # uio[6] = D-, uio[7] = D+
RX_BIT, RX_EVT = 12, 14          # the line decoder's outputs in the engine's pin view
PROGRAM = os.path.join(os.path.dirname(__file__), "..", "programs", "usb_ls_dev.pasm")
USB_LS_BITINC = 1966             # 1.5 / 50 x 65536 = 1966.08
# LINECFG: RX_PIN = D-, EN, NRZI, STUFF 6, ONES, SE0 (docs/isa.md 2.6)
LINECFG = DM | 1 << 4 | 1 << 5 | 6 << 8 | 1 << 11 | 1 << 12
RESIDUE = 0x800D                 # CRC-16 residue (left-justified, poly 0x8005)
RESET_TICKS = 100                # SE0 seen for > 100 ticks (2 us): bus reset
TURNAROUND = 117                 # clocks from the host's EOP (SE0 to J) to our first K

# packet RAM layout (usb_ls_dev.pasm)
RAM_P0, RAM_PN, RAM_HS = 0, 2, 4
RAM_SETUPS, RAM_ACKS, RAM_RESETS = 8, 9, 10
RAM_SETUP_DATA, RAM_OUT_DATA, RAM_TX = 16, 24, 32
# flags
F_SETUP, F_NEWADDR, F_STALL = 0, 1, 2

VID, PID_ = 0x1209, 0x0001       # pid.codes test PID: for testing only
DEVICE = bytes([18, 1, 0x10, 0x01, 0xFF, 0, 0, 8, VID & 255, VID >> 8, PID_ & 255, PID_ >> 8,
                0x00, 0x01, 1, 2, 3, 1])
CONFIG = bytes([9, 2, 18, 0, 1, 1, 0, 0x80, 50,          # bus powered, 100 mA
                9, 4, 0, 0, 0, 0xFF, 0, 0, 0])           # one vendor interface, EP0 only
STRINGS = ["Chronium project", "Chronium USB low-speed device", "0001"]


def string_descriptor(i):
    if i == 0:
        return bytes([4, 3, 0x09, 0x04])                 # English (US)
    s = STRINGS[i - 1].encode("utf-16-le")
    return bytes([2 + len(s), 3]) + s


def token_preset(addr, endp=0):
    """The CRC preset P after which a token's 16 bits (address, endpoint,
    CRC-5, sent LSB first) leave the residue: the CRC-16 run backwards
    from RESIDUE over those bits. Any other 16 bits leave something else."""
    v = (addr & 0x7F) | (endp & 15) << 7
    v |= usb.crc5(v) << 11
    crc = RESIDUE
    for i in reversed(range(16)):
        b = (v >> i) & 1
        fb = crc & 1                      # 0x8005 has bit 0 set: the feedback shows there
        prev = (crc ^ (0x8005 if fb else 0)) >> 1
        crc = prev | (fb ^ b) << 15
    return crc


def describe_request(req):
    """A SETUP's 8 bytes in words: 'GET_DESCRIPTOR string 2 (255 bytes)'."""
    bm, r, value, length = req[0], req[1], req[2] | req[3] << 8, req[6] | req[7] << 8
    if bm == 0x80 and r == 6:
        kind = {1: "device", 2: "configuration", 3: "string"}.get(value >> 8, f"type {value >> 8}")
        return f"GET_DESCRIPTOR {kind} {value & 255} ({length} bytes)"
    names = {(0, 5): "SET_ADDRESS", (0, 9): "SET_CONFIGURATION", (0x80, 0): "GET_STATUS",
             (0x80, 8): "GET_CONFIGURATION"}
    if (bm, r) in names:
        return f"{names[bm, r]} {value}"
    return f"request {req.hex(' ')} (STALLed)"


def handshake_word(pid):
    return 0x80 | usb.pid_byte(pid) << 8


def staged_words(pid, payload):
    words = [0x80 | usb.pid_byte(pid) << 8, 8 * len(payload)]
    p = bytes(payload) + b"\x00" * (len(payload) & 1)
    return words + [p[i] | p[i + 1] << 8 for i in range(0, len(p), 2)]


def usb_dev_cfg():
    return EngineConfig(out_base=DM, out_count=2, set_base=DM, set_count=2,
                        in_base=RX_BIT, jmp_pin=RX_EVT, in_right=True, out_right=True,
                        autopull=True, pull_thresh=16, crc_in=True, crc_out=True,
                        crc_poly=0x8005, timeout=RESET_TICKS, y=RESIDUE)


async def usb_dev_start(b):
    """Everything the RP2350 does once, before the PC sees the device."""
    await b.setup(0, assemble_file(PROGRAM), 0, usb_dev_cfg())
    # the line decoder: BITINC, SAMPLE, then LINECFG without EN, then with it
    await b.apply(ext_writes(0, {1: USB_LS_BITINC, 2: 0x80, 0: LINECFG & ~0x10})
                  + ext_writes(0, {0: LINECFG}))
    await b.ram_write(0, [token_preset(0), RESIDUE, token_preset(0), RESIDUE,
                          handshake_word(usb.PID_ACK), handshake_word(usb.PID_NAK),
                          handshake_word(usb.PID_STALL), 0, 0, 0, 0])
    await b.write(A_FLAG_CLR, 0x3F)
    await b.write(A_MAC_CTRL, 4)          # EN, owner engine 0
    await b.start(1)


class Rp2350:
    """The device's firmware side: requests and descriptor bytes."""

    def __init__(self, b, latency=0, seed=1):
        self.b = b
        self.latency = latency   # up to this many clocks of extra delay per answer
        self.rng = random.Random(seed)
        self.counts = None
        self.queue = []          # packets still to stage: (pid, payload)
        self.addr = 0
        self.pending_addr = None
        self.requests = []       # the SETUPs seen, as bytes
        self.staged = 0

    async def stop_tx(self):
        b = self.b
        await b.dma_wide(0, RAM_TX, 0)
        if (await b.read(0x40 + R_STATUS, pop=False)) >> 5 & 7:
            await b.write(A_CTRL, ctrl(enable=1, flush=1))   # stale words in the TX FIFO

    async def stage(self):
        if self.latency:                                  # a slower RP2350
            await self.b.run(self.rng.randrange(self.latency))
        pid, payload = self.queue.pop(0)
        words = staged_words(pid, payload)
        await self.b.ram_write(RAM_TX, words)
        await self.b.dma_wide(0, RAM_TX, len(words))
        self.staged += 1

    def answer(self, req):
        """The packets (pid, payload) for a request, or None to STALL."""
        bm, r, value = req[0], req[1], req[2] | req[3] << 8
        length = req[6] | req[7] << 8
        data = None
        if bm == 0x80 and r == 6:                        # GET_DESCRIPTOR
            kind, idx = value >> 8, value & 255
            if kind == 1:
                data = DEVICE
            elif kind == 2:
                data = CONFIG
            elif kind == 3 and idx <= len(STRINGS):
                data = string_descriptor(idx)
        elif bm == 0x80 and r == 0:                      # GET_STATUS (device)
            data = b"\x00\x00"
        elif bm == 0x80 and r == 8:                      # GET_CONFIGURATION
            data = bytes([1])
        elif bm == 0 and r in (5, 9):                    # SET_ADDRESS, SET_CONFIGURATION
            return [(usb.PID_DATA1, b"")]
        if data is None:
            return None
        data = data[:length]
        chunks = [data[i:i + 8] for i in range(0, len(data), 8)]
        if not chunks or (len(data) < length and len(chunks[-1]) == 8):
            chunks.append(b"")                           # end with a short packet
        return [(usb.PID_DATA1 if i % 2 == 0 else usb.PID_DATA0, c) for i, c in enumerate(chunks)]

    async def poll(self):
        b = self.b
        counts = await b.ram_read(RAM_SETUPS, 3)
        if self.counts is None:
            self.counts = counts
            return
        setups, acks, resets = (c != o for c, o in zip(counts, self.counts))
        self.counts = counts
        if resets:
            await self.stop_tx()
            await b.write(A_FLAG_CLR, 1 << F_NEWADDR | 1 << F_STALL)
            self.queue, self.addr, self.pending_addr = [], 0, None
        if acks:
            if self.pending_addr is not None:
                self.addr, self.pending_addr = self.pending_addr, None
            if self.queue:
                await self.stage()
        if setups:
            words = await b.ram_read(RAM_SETUP_DATA, 4)
            req = bytes(sum(([w & 255, w >> 8] for w in words), []))
            self.requests.append(req)
            await self.stop_tx()
            self.queue = []
            packets = self.answer(req)
            if packets is None:
                await b.write(A_FLAG_SET, 1 << F_STALL)
            else:
                if req[0] == 0 and req[1] == 5:          # SET_ADDRESS
                    self.pending_addr = req[2] & 0x7F
                    await b.ram_write(RAM_PN, [token_preset(self.pending_addr), RESIDUE])
                    await b.write(A_FLAG_SET, 1 << F_NEWADDR)
                self.queue = packets
                await self.stage()
            # Clear "SETUP pending" unless another SETUP came meanwhile (the
            # engine counts it before it sets the flag): that one is next.
            if (await b.ram_read(RAM_SETUPS, 1))[0] == counts[0]:
                await b.write(A_FLAG_CLR, 1 << F_SETUP)


async def run_device(b, host, limit=60_000_000, latency=0, seed=1):
    """Start the chip, then be the RP2350 until the host's script is done."""
    await usb_dev_start(b)
    host.attach()
    fw = Rp2350(b, latency, seed)
    t0 = b.cycles
    while not host.done:
        await fw.poll()
        if b.cycles - t0 > limit:
            raise TimeoutError("the host's script did not finish")
    return fw


def check_enumeration(host, fw):
    """What every run must show: no host-side error, the descriptors and
    the requests as sent, the address switch, every reply in the window."""
    assert not host.errors, host.errors[:8]
    r = host.result
    assert r["device64"] == DEVICE and r["device"] == DEVICE, r
    assert r["config9"] == CONFIG[:9] and r["config"] == CONFIG, r
    assert r["string0"] == string_descriptor(0)
    for i, name in enumerate(("manufacturer", "product", "serial")):
        assert r[name] == string_descriptor(i + 1), (name, r.get(name))
    assert r.get("stalled") and r["status"] == b"\x00\x00", r
    assert fw is None or fw.addr == host.addr, (fw.addr, host.addr)
    assert host.counts["reset"] == 2, host.counts
    # Clock-exact: every reply starts TURNAROUND clocks after the J on the
    # wires, every line state is 33 clocks, every EOP 66 clocks of SE0. The
    # RTL and gate-level runs of this scenario check the same numbers.
    assert {g for _, g in host.turnarounds} == {TURNAROUND}, sorted(set(host.turnarounds))
    assert host.cells == {33} and host.eops == {66}, (host.cells, host.eops)


LINUX_TIMING = dict(reset_ms=10.0, recovery_ms=10.0, settle_ms=10.0)
SHORT_TIMING = dict(reset_ms=0.1, recovery_ms=0.1, settle_ms=2.0)


async def usb_device_enum(b, seed=1, latency=2000, timing=SHORT_TIMING):
    """A USB low-speed device on two uio pins enumerates against a
    reference host that follows Linux's order (reset, GET_DESCRIPTOR 64,
    reset, SET_ADDRESS, 10 ms, device, configuration, strings,
    SET_CONFIGURATION), with a random host clock error, edge jitter and
    gaps. Resets are 0.1 ms and SET_ADDRESS's wait 2 ms here (the spec's
    minimum; Linux waits 10 ms: LINUX_TIMING, run on the model by the
    sigrok check's real-timing variant). The engine answers every packet
    (ACK, NAK, STALL, DATA0/1) 3.5 bit times after the host's EOP (allowed:
    2 to 6.5), encodes its packets itself and switches to the new address
    on its own; the RP2350 side only supplies descriptor bytes. Untested on
    hardware."""
    host = b.gpio(UsbLsHost(DP, DM, seed=seed, **timing))
    b.usb_host = host
    fw = await run_device(b, host, latency=latency, seed=seed)
    check_enumeration(host, fw)
    return host, fw


async def usb_device_robust(b, seed=7):
    """The device stays silent for another address, another endpoint, a bad
    CRC-5 or CRC-16 and data without a token; it falls back to address 0 on
    a bus reset, also in the middle of a transfer; it answers after each."""
    host = b.gpio(UsbLsHost(DP, DM, seed=seed, reset_ms=0.1, recovery_ms=0.1,
                            script="robustness"))
    fw = await run_device(b, host, latency=2000, seed=seed)
    assert not host.errors, host.errors[:8]
    r = host.result
    assert r["first"] == r["moved"] == r["after_reset"] == DEVICE[:8], r
    assert r["part"] == CONFIG[:8], r
    assert fw.addr == 0, fw.addr
    assert {g for _, g in host.turnarounds} == {TURNAROUND}, sorted(set(host.turnarounds))
    assert host.cells == {33} and host.eops == {66}, (host.cells, host.eops)
    return host, fw


USB_SCENARIOS = [usb_device_enum, usb_device_robust]
