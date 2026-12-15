"""USB low-speed HID keyboard on Chronium: the host (RP2350) side and the scenario.

The engine program is sw/programs/usb_ls_hid.pasm: usb_ls_dev.pasm (see
usbdev.py, whose host contract this extends) plus an interrupt IN endpoint 1.
The engine checks an IN token to endpoint 1 with one more compare (residue
0x8623, RAM 7) and answers it from the TX FIFO only when flag 6 says the
staged packet is endpoint 1's. What the RP2350 adds:

- descriptors for a boot keyboard (one interface, class 3, subclass 1,
  protocol 1; endpoint 0x81, interrupt, 8 bytes, every 10 ms) and the
  63-byte boot keyboard report descriptor (HID 1.11, Appendix E.6);
- the HID class requests: GET_DESCRIPTOR(HID / report) at the interface,
  SET_IDLE, SET_PROTOCOL, SET_REPORT (the LED byte arrives in RAM 24),
  GET_IDLE, GET_PROTOCOL, GET_REPORT;
- key reports: each character is a press report then an all-zero release
  report, staged on endpoint 1 with DATA0/DATA1 alternating, one at a time.

One TX FIFO serves both endpoints, so the host never stages for both at
once:

- endpoint 1 is staged (flag 6 set first, then the words) only when the
  device is configured, no endpoint 0 packet is staged or waiting for its
  ACK, and no SETUP is pending;
- a host ACK while flag 6 is set is endpoint 1's: the report was taken, the
  toggle flips, flag 6 is cleared;
- a SETUP while an endpoint 1 report is staged: the engine NAKs every IN
  while the SETUP is pending (flag 0), so the report cannot leave any more.
  The RP2350 flushes it, clears flag 6, answers the SETUP, and stages the
  same report again later with the same toggle.

The counters are read in one burst in RAM order (SETUPs, then ACKs). A
host ACK on the wire comes before any later SETUP, so a burst that shows a
new SETUP also shows every ACK before it.

VID/PID: 0x1209/0x0002 is a PLACEHOLDER (a pid.codes test PID, for private
testing only). It must be replaced by an allocated PID before the device
is shown to anyone else.
"""

from . import usb, usbdev
from .asm import assemble_file
from .host import ext_writes
from .model import A_FLAG_CLR, A_FLAG_SET, A_MAC_CTRL
from .usbdev import (DM, DP, F_NEWADDR, F_SETUP, F_STALL, LINECFG, RAM_OUT_DATA, RAM_PN,
                     RAM_SETUP_DATA, RAM_SETUPS, RAM_TX, RESIDUE, SHORT_TIMING, USB_LS_BITINC,
                     UsbLsHost, handshake_word, staged_words, string_descriptor, token_preset,
                     usb_dev_cfg)
import os

PROGRAM = os.path.join(os.path.dirname(__file__), "..", "programs", "usb_ls_hid.pasm")
RAM_EP1 = 7                     # the residue of an IN to endpoint 1
F_EP1 = 6                       # the staged packet is endpoint 1's


def ep1_residue():
    """The CRC-16 an IN token to endpoint 1 leaves from the endpoint-0
    preset: the same for every address (the CRC is affine)."""
    from .model import crc_step
    tok = usb.token(usb.PID_IN, 0, 1)
    crc = token_preset(0)
    for i in range(16):
        crc = crc_step(crc, 0x8005, ((tok[1] | tok[2] << 8) >> i) & 1)
    return crc


EP1_RESIDUE = 0x8623

# PLACEHOLDER VID/PID: pid.codes test PID, for private testing only. The
# owner replaces PID_ with an allocated one before any public showing.
VID, PID_ = 0x1209, 0x0002
DEVICE = bytes([18, 1, 0x10, 0x01, 0, 0, 0, 8, VID & 255, VID >> 8, PID_ & 255, PID_ >> 8,
                0x00, 0x01, 1, 2, 3, 1])                 # class at the interface
# HID 1.11 Appendix E.6: the boot keyboard report descriptor
REPORT_DESC = bytes([
    0x05, 0x01, 0x09, 0x06, 0xA1, 0x01,                  # Generic Desktop, Keyboard, Application
    0x05, 0x07, 0x19, 0xE0, 0x29, 0xE7, 0x15, 0x00, 0x25, 0x01,
    0x75, 0x01, 0x95, 0x08, 0x81, 0x02,                  # 8 modifier bits (Input, Var)
    0x95, 0x01, 0x75, 0x08, 0x81, 0x01,                  # 1 reserved byte (Input, Const)
    0x95, 0x05, 0x75, 0x01, 0x05, 0x08, 0x19, 0x01, 0x29, 0x05,
    0x91, 0x02,                                          # 5 LEDs (Output, Var)
    0x95, 0x01, 0x75, 0x03, 0x91, 0x01,                  # 3 bits padding (Output, Const)
    0x95, 0x06, 0x75, 0x08, 0x15, 0x00, 0x25, 0x65, 0x05, 0x07, 0x19, 0x00, 0x29, 0x65,
    0x81, 0x00,                                          # 6 key codes (Input, Array)
    0xC0])
HID_DESC = bytes([9, 0x21, 0x11, 0x01, 0, 1, 0x22, len(REPORT_DESC), 0])
CONFIG = bytes([9, 2, 34, 0, 1, 1, 0, 0x80, 50,          # bus powered, 100 mA
                9, 4, 0, 0, 1, 3, 1, 1, 0,               # HID, boot, keyboard, 1 endpoint
                *HID_DESC,
                7, 5, 0x81, 3, 8, 0, 10])                # EP1 IN, interrupt, 8 bytes, 10 ms
STRINGS = ["Chronium project", "Chronium USB keyboard", "0001"]

# US layout: character -> (modifier, usage). Shift = left shift (0x02).
_PLAIN = {**{chr(ord("a") + i): 4 + i for i in range(26)},
          **{"1234567890"[i]: 30 + i for i in range(10)},
          "\n": 40, "\t": 43, " ": 44, "-": 45, "=": 46, "[": 47, "]": 48, "\\": 49,
          ";": 51, "'": 52, "`": 53, ",": 54, ".": 55, "/": 56}
_SHIFTED = {**{chr(ord("A") + i): 4 + i for i in range(26)},
            **{"!@#$%^&*()"[i]: 30 + i for i in range(10)},
            "_": 45, "+": 46, "{": 47, "}": 48, "|": 49, ":": 51, '"': 52, "~": 53,
            "<": 54, ">": 55, "?": 56}
KEYMAP = {**{c: (0, k) for c, k in _PLAIN.items()}, **{c: (2, k) for c, k in _SHIFTED.items()}}


def key_reports(text):
    """Press and release reports (8 bytes each) that type text."""
    out = []
    for ch in text:
        if ch not in KEYMAP:
            raise ValueError(f"no key for {ch!r} on a US keyboard")
        mod, key = KEYMAP[ch]
        out += [bytes([mod, 0, key, 0, 0, 0, 0, 0]), bytes(8)]
    return out


def typed(reports):
    """The text a host types from a list of reports (US layout)."""
    rev = {v: c for c, v in KEYMAP.items()}
    s, prev = "", bytes(8)
    for r in reports:
        for code in r[2:]:
            if code and code not in prev[2:]:
                s += rev.get((r[0] & 0x22 and 2, code), f"<{code:#x}>")
        prev = r
    return s


def string_desc(i):
    if i == 0:
        return string_descriptor(0)
    s = STRINGS[i - 1].encode("utf-16-le")
    return bytes([2 + len(s), 3]) + s


def describe_request(req):
    """A SETUP's 8 bytes in words, with the HID class requests named."""
    bm, r, value, length = req[0], req[1], req[2] | req[3] << 8, req[6] | req[7] << 8
    if bm == 0x81 and r == 6:
        kind = {0x21: "HID", 0x22: "report"}.get(value >> 8, f"type {value >> 8:#x}")
        return f"GET_DESCRIPTOR {kind} ({length} bytes)"
    hid = {(0x21, 0x0A): "SET_IDLE", (0x21, 0x0B): "SET_PROTOCOL", (0x21, 0x09): "SET_REPORT",
           (0xA1, 0x02): "GET_IDLE", (0xA1, 0x03): "GET_PROTOCOL", (0xA1, 0x01): "GET_REPORT",
           (0x02, 0x01): "CLEAR_FEATURE (endpoint)", (0x01, 0x0B): "SET_INTERFACE"}
    if (bm, r) in hid:
        return f"{hid[bm, r]} {value:#06x}"
    return usbdev.describe_request(req)


async def usb_hid_start(b):
    """Everything the RP2350 does once, before the PC sees the keyboard."""
    await b.setup(0, assemble_file(PROGRAM), 0, usb_dev_cfg())
    await b.apply(ext_writes(0, {1: USB_LS_BITINC, 2: 0x80, 0: LINECFG & ~0x10})
                  + ext_writes(0, {0: LINECFG}))
    await b.ram_write(0, [token_preset(0), RESIDUE, token_preset(0), RESIDUE,
                          handshake_word(usb.PID_ACK), handshake_word(usb.PID_NAK),
                          handshake_word(usb.PID_STALL), EP1_RESIDUE, 0, 0, 0])
    await b.write(A_FLAG_CLR, 0x7F)
    await b.write(A_MAC_CTRL, 4)          # EN, owner engine 0
    await b.start(1)


class HidKeyboard(usbdev.Rp2350):
    """The keyboard's firmware side: requests, descriptors and key reports."""

    def __init__(self, b, latency=0, seed=1):
        super().__init__(b, latency, seed)
        self.configured = False
        self.ep0_busy = False     # an endpoint 0 packet is staged and not yet ACKed
        self.ep1_busy = False     # an endpoint 1 report is staged (flag 6)
        self.toggle = usb.PID_DATA0
        self.reports = []         # key reports still to send
        self.sent = []            # key reports the PC ACKed
        self.cancels = 0          # reports taken back for a SETUP
        self.leds = None          # the last LED byte from SET_REPORT
        self.request = None       # the SETUP being answered

    def type(self, text):
        self.reports += key_reports(text)

    async def stage(self):
        await super().stage()
        self.ep0_busy = True

    def answer(self, req):
        bm, r, value = req[0], req[1], req[2] | req[3] << 8
        length = req[6] | req[7] << 8
        data = None
        if bm == 0x80 and r == 6:                        # GET_DESCRIPTOR (device)
            kind, idx = value >> 8, value & 255
            data = {1: DEVICE, 2: CONFIG}.get(kind)
            if kind == 3 and idx <= len(STRINGS):
                data = string_desc(idx)
        elif bm == 0x81 and r == 6:                      # GET_DESCRIPTOR (interface)
            data = {0x21: HID_DESC, 0x22: REPORT_DESC}.get(value >> 8)
        elif bm == 0x80 and r == 0:                      # GET_STATUS (device)
            data = b"\x00\x00"
        elif bm in (0x81, 0x82) and r == 0:              # GET_STATUS (interface, endpoint)
            data = b"\x00\x00"
        elif bm == 0x80 and r == 8:                      # GET_CONFIGURATION
            data = bytes([int(self.configured)])
        elif bm == 0x81 and r == 0x0A:                   # GET_INTERFACE
            data = b"\x00"
        elif bm == 0xA1 and r == 0x01:                   # GET_REPORT: no keys down
            data = bytes(8)
        elif bm == 0xA1 and r == 0x02:                   # GET_IDLE
            data = b"\x00"
        elif bm == 0xA1 and r == 0x03:                   # GET_PROTOCOL: report
            data = b"\x01"
        elif (bm, r) in ((0, 5), (0, 9), (0x21, 0x0A), (0x21, 0x0B), (0x21, 0x09),
                         (0x02, 0x01), (0x01, 0x0B)):
            # SET_ADDRESS, SET_CONFIGURATION, SET_IDLE, SET_PROTOCOL,
            # SET_REPORT (its data stage is ACKed by the engine),
            # CLEAR_FEATURE(endpoint halt), SET_INTERFACE: an empty status
            return [(usb.PID_DATA1, b"")]
        if data is None:
            return None
        data = data[:length]
        chunks = [data[i:i + 8] for i in range(0, len(data), 8)]
        if not chunks or (len(data) < length and len(chunks[-1]) == 8):
            chunks.append(b"")
        return [(usb.PID_DATA1 if i % 2 == 0 else usb.PID_DATA0, c) for i, c in enumerate(chunks)]

    async def cancel_ep1(self):
        """Take back a staged report (only while a SETUP is pending: the
        engine NAKs every IN then, so the report cannot be leaving)."""
        await self.stop_tx()
        await self.b.write(A_FLAG_CLR, 1 << F_EP1)
        self.ep1_busy = False
        self.cancels += 1

    async def stage_ep1(self):
        b = self.b
        words = staged_words(self.toggle, self.reports[0])
        await b.write(A_FLAG_SET, 1 << F_EP1)            # before the words: an EP0 IN NAKs
        await b.ram_write(RAM_TX, words)
        await b.dma_wide(0, RAM_TX, len(words))
        self.ep1_busy = True

    def _done(self, req):
        """The request whose status stage has just finished."""
        bm, r, value = req[0], req[1], req[2] | req[3] << 8
        if (bm, r) == (0, 9):                            # SET_CONFIGURATION
            self.configured = value != 0
            self.toggle = usb.PID_DATA0
        elif (bm, r) == (0x02, 0x01) and req[4] == 0x81:  # CLEAR_FEATURE(halt), EP1
            self.toggle = usb.PID_DATA0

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
            await b.write(A_FLAG_CLR, 1 << F_NEWADDR | 1 << F_STALL | 1 << F_EP1)
            self.queue, self.addr, self.pending_addr = [], 0, None
            self.ep0_busy = self.ep1_busy = self.configured = False
            self.request = None
        if acks:
            if self.ep1_busy:                            # the PC took the report
                await b.write(A_FLAG_CLR, 1 << F_EP1)
                self.sent.append(self.reports.pop(0))
                self.toggle ^= usb.PID_DATA0 ^ usb.PID_DATA1
                self.ep1_busy = False
            else:
                self.ep0_busy = False
                if self.pending_addr is not None:
                    self.addr, self.pending_addr = self.pending_addr, None
                if self.queue:
                    await self.stage()
                elif self.request is not None:
                    if self.request[0] & 0x80 == 0:      # a write: its status was our packet
                        if self.request[:2] == bytes([0x21, 0x09]):
                            self.leds = (await b.ram_read(RAM_OUT_DATA, 1))[0] & 255
                        self._done(self.request)
                    self.request = None
        if setups:
            if self.ep1_busy:
                await self.cancel_ep1()
            words = await b.ram_read(RAM_SETUP_DATA, 4)
            req = bytes(sum(([w & 255, w >> 8] for w in words), []))
            self.requests.append(req)
            await self.stop_tx()
            self.queue, self.ep0_busy, self.request = [], False, req
            packets = self.answer(req)
            if packets is None:
                await b.write(A_FLAG_SET, 1 << F_STALL)
                self.request = None
            else:
                if req[0] == 0 and req[1] == 5:          # SET_ADDRESS
                    self.pending_addr = req[2] & 0x7F
                    await b.ram_write(RAM_PN, [token_preset(self.pending_addr), RESIDUE])
                    await b.write(A_FLAG_SET, 1 << F_NEWADDR)
                self.queue = packets
                await self.stage()
            if (await b.ram_read(RAM_SETUPS, 1))[0] == counts[0]:
                await b.write(A_FLAG_CLR, 1 << F_SETUP)
            return                                       # stage endpoint 1 next time
        if (self.configured and self.reports and not self.ep1_busy and not self.ep0_busy
                and not self.queue):
            await self.stage_ep1()


async def run_keyboard(b, host, text, limit=120_000_000, latency=0, seed=1):
    """Start the chip, then be the RP2350 until the host's script is done:
    answer the PC, and type text once the PC has configured the keyboard."""
    await usb_hid_start(b)
    host.attach()
    fw = HidKeyboard(b, latency, seed)
    fw.type(text)
    t0 = b.cycles
    while not host.done:
        await fw.poll()
        if b.cycles - t0 > limit:
            raise TimeoutError("the host's script did not finish")
    return fw


def check_keyboard(host, fw, text):
    """What every run must show: the descriptors as sent, the HID requests
    answered, the text typed exactly once, every reply in the window."""
    assert not host.errors, host.errors[:8]
    r = host.result
    assert r["device8"] == DEVICE[:8] and r["device"] == DEVICE, r
    assert r["config9"] == CONFIG[:9] and r["config"] == CONFIG, r
    assert r["string0"] == string_desc(0)
    for i, name in enumerate(("manufacturer", "product", "serial")):
        assert r[name] == string_desc(i + 1), (name, r.get(name))
    assert r["hid"] == HID_DESC and r["report_desc"] == REPORT_DESC, r
    assert r.get("stalled"), r
    reps = r["reports"]
    assert reps == key_reports(text), (reps, key_reports(text))
    assert typed(reps) == text, typed(reps)
    assert fw is None or (fw.sent == reps and not fw.reports), (fw.sent, fw.reports)
    assert fw is None or fw.addr == host.addr, (fw.addr, host.addr)
    assert host.counts["reset"] == 2, host.counts
    assert {g for _, g in host.turnarounds} == {usbdev.TURNAROUND}, sorted(set(host.turnarounds))
    assert host.cells == {33} and host.eops == {66}, (host.cells, host.eops)


TEXT = "Chronium"


async def usb_hid_keyboard(b, seed=1, latency=2000, text=TEXT, poll_ms=1.0, timing=SHORT_TIMING):
    """A USB low-speed HID boot keyboard on two uio pins: a reference host
    enumerates it (standard requests, then GET_DESCRIPTOR HID and report,
    SET_IDLE, SET_PROTOCOL, SET_REPORT), then polls interrupt endpoint 1
    and reads the key reports that type "Chronium", press and release for
    each letter, DATA0/DATA1 alternating. A SET_REPORT arrives in the middle
    of the typing, while a report is staged: the RP2350 takes the report
    back and sends it after. The engine checks endpoint 1's tokens with one
    more CRC compare and answers every packet 3.5 bit times after the
    host's EOP. Endpoint 1 is polled every frame (1 ms) here to keep the run
    short; a real host polls every 8-10 ms. Untested on hardware."""
    host = UsbLsHost(DP, DM, seed=seed, script="hid_keyboard", **timing)
    host.poll_ms, host.want, host.led_after = poll_ms, len(text), min(5, 2 * len(text) - 1)
    host = b.gpio(host)
    b.usb_host = host
    fw = await run_keyboard(b, host, text, latency=latency, seed=seed)
    check_keyboard(host, fw, text)
    assert fw.leds == 2, fw.leds
    return host, fw


HID_SCENARIOS = [usb_hid_keyboard]
