"""Chronium as a USB full-speed host for a class-compliant USB-MIDI keyboard.

Firmware only: the chip is unchanged. Simulation only so far: nothing here
has run on a board, and it is not a compliant USB host (see "Limits").

    cd sw
    python3 -m pemu.usbmidi sim              # the model against the device model, ~2 min
    python3 -m pemu.usbmidi sim --fussy      # the fussy device
    python3 -m pemu.usbmidi sigrok           # sigrok's decoders read a simulated run
    python3 -m pemu.usbmidi board            # the Basys 3 with a keyboard on JA8/JA9
    python3 -m pemu.usbmidi program          # print usb_host_tx.pasm (address 1, endpoint 1)

Who does what
-------------
Engine 0, usb_host_tx (generated here by `tx_source`): the bus reset, a
start-of-frame packet (SOF) every 50,000 clocks (1.000 ms), then one
transaction per frame: either the IN token of the keyboard's endpoint (while
flag 1, POLL, is set), or one staged transaction that the Mac put in the
packet RAM (flag 0, GO, once). After the transaction it raises flag 2
(LISTEN) and waits for flag 3 (GOOD); if GOOD comes it sends ACK.
Engine 1, usb_host/usb_host_rx.pasm: receives the device's reply with the line
decoder, checks the CRC-16 on chip, raises GOOD for good data, and writes
the reply and a status word to an RX DMA ring over the packet RAM.
Engine 2: the I2S synth voice (pemu/i2s_synth.py) for the MAX98357A amp.
The Mac (this file), over the register interface, at its own pace: builds
the control transfers of enumeration one transaction at a time, reads the
ring, drops repeated packets by their DATA0/DATA1 toggle, parses the 4-byte
USB-MIDI events and sets the synth's note. So SOF timing, the IN token, the
receive, the CRC check and the ACK are on chip; the enumeration sequence
and the note mapping are on the Mac.

Transmit timing
---------------
A full-speed bit is 83.33 ns = 4.1667 clocks at 50 MHz. Six bits are exactly
25 clocks. Bit k of a packet changes the pins at clock 25 * (k // 6) +
(0, 4, 8.5, 12.5, 16.5, 21)[k % 6]: the half clocks are `mov pins, x late`
(docs/isa.md, "Half-clock timing"). Every edge is within 1/6 clock (3.33 ns)
of the ideal 12.000 Mbit/s grid. SOF, the IN token and ACK are straight-line
code: one instruction per edge, with its delay field holding the level. A
staged transaction is a stream of 2-bit line states (J = 1, K = 2, SE0 = 0)
from the TX FIFO, played by a 6-phase loop on the same grid.

Limits
------
- Not a compliant host. USB 2.0 allows a full-speed driver 3.5 ns of jitter
  to the next transition (TDJ1, table 7-9, for a hub or host; to be checked
  against the document); the firmware's grid alone uses 3.33 ns of it,
  before any pad or trace. Receivers are specified to accept far more.
- The SOF frame number is always 0. USB-MIDI has no isochronous endpoints.
- No hubs, no low-speed devices, no suspend/resume, no OUT data to the
  keyboard (so no LEDs or MIDI to the device), one device at address 1.
- A reply is ACKed whenever its CRC-16 checks, whatever its PID or toggle;
  the Mac drops repeats afterwards. That is what a host does for a repeat.
- The Mac is in the note path: key to sound includes a serial round trip.
"""

import os
import sys

from . import usb
from .asm import assemble, assemble_file
from .host import EngineConfig, config_writes, ctrl, ctrl2, ext_writes, load_writes
from .model import (A_CTRL, A_CTRL2, A_DMA0_ADDR, A_FLAG_CLR, A_FLAG_SET, A_PIN_CLR, A_PIN_IN,
                    A_PIN_OE, R_CRC, R_Y, engine_base)

CLK_HZ = 50_000_000
DP, DM = 5, 6                     # uio[5] = D+ (JA8), uio[6] = D- (JA9)
BCLK, WS, DIN = 2, 3, 4           # the I2S amp (JA3, JA4, JA7), as on branch audio-shield
E_TX, E_RX, E_SYNTH = 0, 1, 2
F_GO, F_POLL, F_LISTEN, F_GOOD = 0, 1, 2, 3
J, K, SE0 = 1, 2, 0               # pin values: bit 0 = D+, bit 1 = D-
FRAME = 50_000                    # clocks per frame: 1.000 ms
BIT = 25 / 6                      # clocks per bit
GRID = (0, 4, 8, 12, 16, 21)      # the tick of each bit in a 6-bit, 25-clock group
LATE = (0, 0, 1, 1, 1, 0)         # ...and whether its pads change half a clock later
PERIOD_REG = FRAME - 5            # the CRC register: FRAME minus the sleep's own 5 ticks
ACK_PAD = 11                      # delay ticks after GOOD before the ACK code starts
TX_TIMEOUT = 3_000                # ticks the transmitter waits for GOOD (a 64-byte reply: 2,900)
RX_TIMEOUT = 75                   # ticks the receiver waits for a SYNC (18 bit times)
RESET_X_BOARD = 0xFFFF            # x 32 ticks = 41.9 ms of SE0
RESET_X_SIM = 400                 # 0.26 ms in simulation (the device model needs 2.5 us)
USB_FS_BITINC = 15729             # 12 / 50 x 65536
RESIDUE = 0x800D
ST_GOOD, ST_NOCRC, ST_SILENT = 0xFFFF, 0x001F, 0x0001
PID_SOF = 0x5
# In a folder of their own: sw/programs/*.pasm also feeds the playground's
# generated data and the timing table, which this branch leaves alone.
PROGRAMS = os.path.join(os.path.dirname(__file__), "..", "programs", "usb_host")
RX_PROGRAM = os.path.join(PROGRAMS, "usb_host_rx.pasm")
TX_PROGRAM = os.path.join(PROGRAMS, "usb_host_tx.pasm")
LINECFG = DP | 1 << 4 | 1 << 5 | 6 << 8 | 1 << 11 | 1 << 12   # EN, NRZI, STUFF 6, ONES, SE0


# ----- line coding -----

def fs_states(packet):
    """Bytes after SYNC -> pin values, one per bit: SYNC, NRZI, bit stuffing,
    then the EOP (SE0, SE0, J)."""
    bits = [0, 0, 0, 0, 0, 0, 0, 1]
    for byte in packet:
        bits += [(byte >> i) & 1 for i in range(8)]
    out, level, ones = [], J, 0
    for b in bits:
        for bb in ([b, 0] if b and ones == 5 else [b]):
            if bb == 0:
                level, ones = (K if level == J else J), 0
            else:
                ones += 1
            out.append(level)
    return out + [SE0, SE0, J]


def sof_packet(frame=0):
    v = frame & 0x7FF
    v |= usb.crc5(v) << 11
    return bytes([usb.pid_byte(PID_SOF), v & 0xFF, v >> 8])


def tick_of(k):
    return 25 * (k // 6) + GRID[k % 6]


def stream_words(*packets, gap=4):
    """A staged transaction for the stream player: [states - 1, states...],
    8 states per word, the first in bits 15:14. The first state (J) is put
    on the pins before they are driven; the packets follow, `gap` bit times
    of J apart (the EOP's J included)."""
    states = []
    for i, p in enumerate(packets):
        if i:
            states += [J] * (gap - 1)
        states += fs_states(p)
    n = len(states)
    states = [J] + states
    states += [J] * (-len(states) % 8)
    words = [n - 1]
    for i in range(0, len(states), 8):
        w = 0
        for s in states[i:i + 8]:
            w = (w << 2) | s
        words.append(w)
    return words


# ----- the transmit program -----

def _packet_code(packet, comment):
    """Straight-line code for one packet: one instruction per edge."""
    states = fs_states(packet)
    ev, prev = [], J
    for k, s in enumerate(states):
        if s != prev:
            ev.append((k, s))
            prev = s
    ev.append((len(states), None))                 # release after one bit of J
    out = [f"    set x, 1                    ; {comment}",
           "    set y, 2",
           "    set pins, 1                 ; J on the outputs before they drive",
           "    set pindirs, 3"]
    for i, (k, s) in enumerate(ev):
        if s is None:
            ins = "set pindirs, 0"
        elif LATE[k % 6]:
            ins = f"mov pins, {('null', 'x', 'y')[s]} late"
        else:
            ins = f"set pins, {s}"
        d = tick_of(ev[i + 1][0]) - tick_of(k) - 1 if i + 1 < len(ev) else 0
        assert 0 <= d <= 31, (comment, k, d)
        name = "release" if s is None else ("SE0", "J", "K")[s]
        out.append(f"    {ins:<22}{f'[{d}]' if d else '':<6}; bit {k}: {name}")
    return out


def tx_source(addr=1, endp=1, frame=0):
    """usb_host_tx for a keyboard at `addr` whose bulk IN endpoint is `endp`."""
    L = []
    emit = L.append
    emit(".program usb_host_tx")
    emit(f"""; GENERATED by sw/pemu/usbmidi.py tx_source(addr={addr}, endp={endp}, frame={frame}).
; USB full-speed host, transmit side (engine 0). The receive side is
; usb_host/usb_host_rx.pasm on engine 1. Written after the hardware was frozen
; (firmware only). Untested on hardware. See sw/pemu/usbmidi.py.
;
; 50 MHz, CLKDIV 0. A bit is 25/6 clocks: bit k of a packet changes the
; pins at clock 25 * (k / 6) + (0, 4, 8.5, 12.5, 16.5, 21)[k % 6]; the half
; clocks are `mov pins, .. late`. Every edge is within 3.33 ns of 12 Mbit/s.
; Pins: OUT_BASE = SET_BASE = D+, D- is the next pin, OUT_COUNT = SET_COUNT
; = 2: value 1 = J (D+ high), 2 = K, 0 = SE0. X = 1 and Y = 2 hold J and K
; for the late writes.
; Config: AUTOPULL 16, shift left, TIMEOUT {TX_TIMEOUT}, CRC = {PERIOD_REG} (the frame
; length minus 5), X = the bus reset's length in units of 32 ticks.
; Flags: 0 GO (the Mac sets it: play the staged transaction once), 1 POLL
; (the Mac sets it: send the IN token every frame), 2 LISTEN (to the
; receiver: the bus is yours), 3 GOOD (from the receiver: good data, ACK it).
; Each frame: SOF, then the staged transaction, or the IN token, or
; nothing; ACK if the receiver reports good data; then sleep until exactly
; {FRAME} ticks after the frame began (ISR holds the start time).
; A staged transaction comes from the TX FIFO (DMA from the packet RAM):
; word 0 = states - 1, then 2-bit line states, first in bits 15:14.""")
    emit(".define GO 0")
    emit(".define POLL 1")
    emit(".define LISTEN 2")
    emit(".define GOOD 3")
    emit(".trap sleep")
    emit("    set pins, 0                 ; bus reset: SE0 for 32 x (X + 1) ticks")
    emit("    set pindirs, 3")
    emit("rst:")
    emit("    jmp x--, rst          [31]")
    emit("    set pindirs, 0              ; the device's pull-up makes J")
    emit("    mov isr, time               ; one idle frame, then SOFs")
    emit("    ljmp sleep")
    emit("to_sleep:")
    emit("    ljmp sleep")
    emit("to_player:")
    emit("    ljmp player")
    emit("frame:")
    emit("    mov isr, time               ; the frame starts here")
    L.extend(_packet_code(sof_packet(frame), f"SOF, frame number {frame}"))
    emit("    clr flag, GOOD")
    emit("    skip !flag GO               ; a staged transaction?")
    emit("    jmp to_player")
    emit("    skip flag POLL              ; polling?")
    emit("    jmp to_sleep")
    L.extend(_packet_code(usb.token(usb.PID_IN, addr, endp), f"IN, address {addr}, endpoint {endp}"))
    emit("listen:")
    emit("    set flag, LISTEN            ; the receiver takes the reply")
    emit(f"    wait 1 flag GOOD timeout [{ACK_PAD}]  ; good data; no flag in {TX_TIMEOUT} ticks: sleep")
    L.extend(_packet_code(usb.handshake(usb.PID_ACK), "ACK"))
    emit("sleep:")
    emit("    mov x, ~time")
    emit("    mov x, x + isr              ; start - now - 1")
    emit("    mov x, x + crc              ; + the frame length")
    emit("tail:")
    emit("    jmp x--, tail")
    emit("    ljmp frame")
    return L


def _layout(lines, extra):
    """Count words; pad to a page start before `extra` (the stream player,
    whose jumps must stay in one page)."""
    n = 0
    for ln in lines:
        t = ln.split(";")[0].strip()
        if not t or t.startswith(".") or t.endswith(":"):
            continue
        n += 2 if t.startswith("ljmp") else 1
    pad = -n % 64
    return lines + [f"; {pad} unused words, so the player starts at word {n + pad} (a page start)"] \
        + ["    .word 0"] * pad + extra


def tx_program_source(addr=1, endp=1, frame=0):
    player = ["player:",
              "    clr flag, GO",
              "    pull                        ; word 0: states - 1",
              "    out y, 16",
              "    out x, 2                    ; the first state (J)",
              "    mov pins, x",
              "    set pindirs, 3"]
    for p in range(6):
        late = " late" if LATE[p] else ""
        d = GRID[(p + 1) % 6] + (25 if p == 5 else 0) - GRID[p] - 3
        player += [f"p{p}:",
                   "    out x, 2",
                   f"    mov pins, x{late}",
                   f"    jmp y--, p{(p + 1) % 6}      [{d}]",
                   "    jmp pdone"]
    player += ["pdone:",
               "    set pindirs, 0              ; release after the EOP's J",
               "    ljmp listen"]
    return "\n".join(_layout(tx_source(addr, endp, frame), player)) + "\n"


_TX_CACHE = {}


def tx_program(addr=1, endp=1):
    if (addr, endp) not in _TX_CACHE:
        _TX_CACHE[addr, endp] = assemble(tx_program_source(addr, endp), "usb_host_tx")
    return _TX_CACHE[addr, endp]


def tx_config(reset_x):
    return EngineConfig(out_base=DP, out_count=2, set_base=DP, set_count=2, autopull=True,
                        pull_thresh=16, timeout=TX_TIMEOUT, crc_init=PERIOD_REG, x=reset_x)


def rx_config():
    return EngineConfig(in_base=12, jmp_pin=14, in_right=True, out_right=True, autopush=True,
                        push_thresh=8, crc_in=True, crc_poly=0x8005, y=RESIDUE,
                        timeout=RX_TIMEOUT)


# ----- the Mac's side -----

class UsbError(Exception):
    pass


class Stall(UsbError):
    pass


def setup_bytes(bm, req, value, index, length):
    return bytes([bm, req, value & 255, value >> 8, index & 255, index >> 8,
                  length & 255, length >> 8])


def split_ring(words, cur):
    """usb_host_rx's words -> [(packet bytes, status)], appended to `cur`'s
    unfinished packet (a list of bytes, kept between calls)."""
    got = []
    for w in words:
        if w & 0xFF:
            got.append((bytes(cur), w))
            del cur[:]
        else:
            cur.append(w >> 8)
    return got


def find_midi_in(config):
    """The MIDIStreaming interface's IN endpoint in a configuration
    descriptor -> (endpoint number, type 2 bulk / 3 interrupt, max packet),
    or None."""
    i, midi = 0, False
    while i + 2 <= len(config) and config[i]:
        n, kind = config[i], config[i + 1]
        d = config[i:i + n]
        if kind == 4 and n >= 9:
            midi = d[5] == 1 and d[6] == 3           # Audio class, MIDIStreaming subclass
        elif kind == 5 and n >= 7 and midi and d[2] & 0x80 and d[3] & 3 in (2, 3):
            return d[2] & 15, d[3] & 3, d[4] | d[5] << 8
        i += n
    return None


def midi_events(payload):
    """A bulk IN payload -> [('on' | 'off' | 'pc' | 'other', a, b, raw 4 bytes)]."""
    out = []
    for i in range(0, len(payload) - 3, 4):
        e = bytes(payload[i:i + 4])
        cin = e[0] & 15
        if e == bytes(4):
            continue                                  # padding
        if cin == 0x9 and e[3]:
            out.append(("on", e[2], e[3], e))
        elif cin in (0x8, 0x9):
            out.append(("off", e[2], 0, e))
        elif cin == 0xC:
            out.append(("pc", e[2], 0, e))
        else:
            out.append(("other", e[2], e[3], e))
    return out


class UsbMidiHost:
    """Drives the three engines through a bench (the model, the RTL under
    cocotb, or the board)."""

    def __init__(self, b, addr=1, endp=1, reset_x=RESET_X_SIM, settle_clocks=100_000,
                 log=lambda s: None):
        self.b, self.addr, self.endp, self.reset_x = b, addr, endp, reset_x
        self.settle = settle_clocks       # after the reset and after SET_ADDRESS
        self.log = log
        self.rp, self.cur, self.events = 0, [], []
        self.mps0 = 8
        self.last_pid = None              # the last DATA PID accepted from the MIDI endpoint
        self.counts = {"transactions": 0, "NAK": 0, "silent": 0, "bad": 0, "repeat": 0,
                       "data": 0}
        self.info = {}

    # ----- start -----

    async def line_state(self):
        """The idle state of the pair: the most common of 5 looks, 20 us
        apart (one look can land inside a 3 us SOF)."""
        seen = []
        for _ in range(5):
            v = await self.b.read(A_PIN_IN, pop=False)
            seen.append({(1, 0): "J", (0, 1): "K", (0, 0): "SE0", (1, 1): "SE1"}[
                (v >> DP & 1, v >> DM & 1)])
            await self.b.run(1000)
        return max(set(seen), key=seen.count)

    async def start(self):
        """Load both engines and start them: engine 0 resets the bus (SE0),
        releases it and sends SOFs."""
        b = self.b
        await b.write(A_CTRL, 0)
        await b.write(A_FLAG_CLR, 0x0F)
        await b.write(A_PIN_CLR, 1 << DP | 1 << DM)
        tx = tx_program(self.addr, self.endp)
        await b.setup(E_TX, tx, 0, tx_config(self.reset_x))
        await b.setup(E_RX, assemble_file(RX_PROGRAM), 0, rx_config())
        await b.apply(ext_writes(E_RX, {1: USB_FS_BITINC, 2: 0x80, 0: LINECFG & ~0x10})
                      + ext_writes(E_RX, {0: LINECFG}))
        await b.dma_wide(E_TX, 0, 0)
        await b.dma_wide(E_RX, 0, 0x7FF, rx=True)
        self.rp, self.cur, self.events, self.last_pid = 0, [], [], None
        await b.write(A_CTRL, ctrl(enable=3, restart=3, flush=3))
        await b.run(32 * (self.reset_x + 1) + self.settle)

    async def stop(self, oe=0):
        """Stop both USB engines and release D+ and D- (`oe`: the PIN_OE
        bits to keep, e.g. the amp's)."""
        await self.b.write(A_FLAG_CLR, 1 << F_POLL | 1 << F_GO)
        await self.b.write(A_CTRL, 0)
        await self.b.write(A_PIN_OE, oe & ~(1 << DP | 1 << DM))

    # ----- the ring -----

    async def fetch(self):
        """Read what the receiver wrote since the last call."""
        b = self.b
        wp = (await b.read(A_DMA0_ADDR + 2 * E_RX, pop=False)) & 1023
        n = (wp - self.rp) % 1024
        if n:
            words = await b.ram_read(self.rp, n)
            self.rp = wp
            self.events += split_ring(words, self.cur)
        return n

    async def transaction(self, *packets, limit=40):
        """Stage one transaction (a token, and a data packet for SETUP and
        OUT), let the chip run it in the next frame, and return the
        device's reply: (packet bytes, status)."""
        b = self.b
        await self.fetch()
        self.events.clear()
        words = stream_words(*packets)
        at = (self.rp + 512) % 1024           # far from where the receiver writes
        await b.ram_write(at, words)
        await b.dma_wide(E_TX, at, len(words))
        await b.write(A_FLAG_SET, 1 << F_GO)
        self.counts["transactions"] += 1
        for _ in range(limit):
            await b.run(FRAME // 4)
            await self.fetch()
            if self.events:
                return self.events.pop(0)
        raise UsbError("the chip did not report a transaction: are the engines running?")

    async def _retry(self, *packets, naks=400):
        """Run a transaction until the device answers with something other
        than NAK. Three bad or missing replies in a row are an error."""
        strikes = 0
        for _ in range(naks):
            pkt, st = await self.transaction(*packets)
            pid = pkt[0] & 15 if pkt else None
            if st == ST_SILENT or pid is None or (st != ST_GOOD and pid in (usb.PID_DATA0, usb.PID_DATA1)):
                self.counts["silent" if st == ST_SILENT else "bad"] += 1
                strikes += 1
                if strikes == 3:
                    raise UsbError("no reply from the device" if st == ST_SILENT
                                   else f"damaged reply {pkt.hex()}")
                continue
            strikes = 0
            if pid == usb.PID_NAK:
                self.counts["NAK"] += 1
                continue
            if pid == usb.PID_STALL:
                raise Stall()
            return pkt
        raise UsbError("NAKed for too long")

    async def _setup_stage(self, addr, setup):
        pkt = await self._retry(usb.token(usb.PID_SETUP, addr, 0),
                                usb.data_packet(usb.PID_DATA0, setup))
        if pkt[0] & 15 != usb.PID_ACK:
            raise UsbError(f"SETUP answered with {pkt.hex()}")

    async def _in_stage(self, addr, want):
        """IN on endpoint 0 until data with the PID `want` (a repeat of the
        packet before it is dropped). The chip has ACKed it already."""
        for _ in range(8):
            pkt = await self._retry(usb.token(usb.PID_IN, addr, 0))
            pid = pkt[0] & 15
            if pid not in (usb.PID_DATA0, usb.PID_DATA1):
                raise UsbError(f"IN answered with {pkt.hex()}")
            if pid == want:
                return bytes(pkt[1:-2])
            self.counts["repeat"] += 1
        raise UsbError("the same data packet again and again")

    async def control_in(self, addr, setup):
        length = setup[6] | setup[7] << 8
        await self._setup_stage(addr, setup)
        data, pid = b"", usb.PID_DATA1
        while len(data) < length:
            chunk = await self._in_stage(addr, pid)
            data += chunk
            pid ^= usb.PID_DATA0 ^ usb.PID_DATA1
            if len(chunk) < self.mps0:
                break
        pkt = await self._retry(usb.token(usb.PID_OUT, addr, 0), usb.data_packet(usb.PID_DATA1, b""))
        if pkt[0] & 15 != usb.PID_ACK:
            raise UsbError(f"status stage answered with {pkt.hex()}")
        return data[:length]

    async def control_nodata(self, addr, setup):
        await self._setup_stage(addr, setup)
        data = await self._in_stage(addr, usb.PID_DATA1)
        if data:
            raise UsbError(f"status stage brought {data.hex()}")

    async def get_descriptor(self, addr, kind, index, length, lang=0):
        return await self.control_in(addr, setup_bytes(0x80, 6, kind << 8 | index, lang, length))

    async def enumerate(self):
        """Address 0: the device descriptor's first 8 bytes; SET_ADDRESS;
        the device and configuration descriptors; the product string;
        SET_CONFIGURATION. -> info, with the MIDI IN endpoint."""
        a, info = self.addr, {}
        self.mps0 = 8
        d8 = await self.get_descriptor(0, 1, 0, 8)
        if len(d8) < 8 or d8[1] != 1:
            raise UsbError(f"not a device descriptor: {d8.hex()}")
        self.mps0 = d8[7]
        await self.control_nodata(0, setup_bytes(0, 5, a, 0, 0))
        await self.b.run(self.settle)                    # 2 ms or more for the new address
        info["device"] = dev = await self.get_descriptor(a, 1, 0, 18)
        c9 = await self.get_descriptor(a, 2, 0, 9)
        info["config"] = cfg = await self.get_descriptor(a, 2, 0, c9[2] | c9[3] << 8)
        info["vid_pid"] = (dev[8] | dev[9] << 8, dev[10] | dev[11] << 8)
        info["product"] = ""
        if dev[15]:
            try:
                s0 = await self.get_descriptor(a, 3, 0, 4)
                lang = s0[2] | s0[3] << 8 if len(s0) >= 4 else 0x0409
                s = await self.get_descriptor(a, 3, dev[15], 255, lang)
                info["product"] = s[2:s[0]].decode("utf-16-le", "replace")
            except UsbError:
                pass                                     # a string is not needed to play
        info["midi_in"] = find_midi_in(cfg)
        if info["midi_in"] is None:
            raise UsbError("no MIDIStreaming IN endpoint in the configuration descriptor")
        await self.control_nodata(a, setup_bytes(0, 9, cfg[5], 0, 0))
        self.info = info
        return info

    async def connect(self):
        """start + enumerate; if the keyboard's endpoint is not the one the
        transmit program was built for, build it again and start over."""
        for _ in range(2):
            await self.start()
            state = await self.line_state()
            if state != "J":
                raise UsbError({"SE0": "no device: D+ and D- are both low",
                                "K": "a low-speed device (D- high): not supported"}.get(
                                    state, "D+ and D- both high: check the wiring"))
            info = await self.enumerate()
            if info["midi_in"][0] == self.endp:
                return info
            self.log(f"the MIDI IN endpoint is {info['midi_in'][0]}, not {self.endp}: "
                     "new transmit program, bus reset, again")
            self.endp = info["midi_in"][0]
        raise UsbError("the endpoint changed between two enumerations")

    # ----- polling -----

    async def poll_start(self):
        await self.fetch()
        self.events.clear()
        self.last_pid = None
        await self.b.write(A_FLAG_SET, 1 << F_POLL)

    async def poll_stop(self):
        await self.b.write(A_FLAG_CLR, 1 << F_POLL)

    async def poll(self):
        """Read the ring -> the new USB-MIDI events, repeats dropped."""
        await self.fetch()
        out = []
        for pkt, st in self.events:
            self.counts["transactions"] += 1
            pid = pkt[0] & 15 if pkt else None
            if st == ST_SILENT or pid is None:
                self.counts["silent"] += 1
            elif pid == usb.PID_NAK:
                self.counts["NAK"] += 1
            elif pid in (usb.PID_DATA0, usb.PID_DATA1):
                if st != ST_GOOD:
                    self.counts["bad"] += 1          # not ACKed: the device sends it again
                elif pid == self.last_pid:
                    self.counts["repeat"] += 1       # our ACK was lost: ACKed again, dropped
                else:
                    self.last_pid = pid
                    self.counts["data"] += 1
                    out += midi_events(pkt[1:-2])
            else:
                self.counts["bad"] += 1
        self.events.clear()
        return out


# ----- the synth voice on engine 2 -----

class Voice:
    """One i2s_synth instrument on engine 2 (square, pulse, triangle or
    drum; the arpeggio needs the packet RAM, which the USB ring uses). Mono,
    last note wins. It never writes PIN_OE, PIN_OUT or CTRL, which would
    disturb the USB engines: only CTRL2 and engine 2's own registers."""

    KINDS = ("square", "pulse", "triangle", "drum")
    SWITCH_KEYS = {96: "square", 95: "pulse", 94: "triangle", 93: "drum"}

    def __init__(self, b, kind="square"):
        from . import i2s_synth
        self.S, self.b, self.kind = i2s_synth, b, kind
        self.held, self.vel = [], 100

    def amp(self):
        return max(1000, self.S.AMP * self.vel // 127)

    async def select(self, kind):
        S, b = self.S, self.b
        await b.write(A_CTRL2, 0)
        await b.write(A_CTRL2, ctrl2(flush=4))
        p = S.program(kind)
        await b.apply(load_writes(E_SYNTH, p, 0) + config_writes(
            E_SYNTH, p, 0, S.config(kind, self.amp() if self.held else 0)))
        self.kind = kind
        await b.write(A_CTRL2, ctrl2(enable=4, restart=4))
        await self._apply(True)

    async def start(self):
        await self.select(self.kind)

    async def note_on(self, note, vel=100):
        if note in self.held:
            self.held.remove(note)
        self.held.append(note)
        self.vel = vel
        await self._apply(True)

    async def note_off(self, note):
        if note in self.held:
            self.held.remove(note)
            if self.kind != "drum":
                await self._apply(False)

    async def _apply(self, new):
        S, b, base = self.S, self.b, engine_base(E_SYNTH)

        async def reg(off, v):
            await b.banked(E_SYNTH, lambda: b.write(base + off, v))
        if self.kind == "drum":
            if new and self.held:
                await b.push(E_SYNTH, 1200 + 30 * self.vel)
        elif self.held:
            await b.push(E_SYNTH, S.increment(S.note_hz(self.held[-1])))
            if self.kind != "triangle":
                await reg(R_CRC, self.amp())
        elif self.kind == "triangle":
            await b.push(E_SYNTH, 0)                 # stop the phase, then park it at 0
            await b.run(3 * S.FRAME_CLOCKS)
            await reg(R_Y, 0x4000)
        else:
            await reg(R_CRC, 0)

    async def event(self, ev):
        kind, a, vel = ev[:3]
        if kind == "pc" or (kind == "on" and a in self.SWITCH_KEYS):
            await self.select(self.KINDS[a % 4] if kind == "pc" else self.SWITCH_KEYS[a])
        elif kind == "on":
            await self.note_on(a, vel)
        elif kind == "off":
            await self.note_off(a)


async def pins_for_amp(b):
    """Drive the three I2S pins. Called before the USB engines start: a
    PIN_OE write while engine 0 drives D+/D- would release them for a clock."""
    await b.write(A_PIN_OE, 1 << BCLK | 1 << WS | 1 << DIN)


# ----- the scenario: reset, enumeration, notes, sound -----

TEST_NOTES = [84, 88, 91, 87, 79, 86, 89, 85, 81, 90]     # 10 notes, C5 and up (short periods)
LIMITS = {
    # USB 2.0, in 50 MHz clocks. Bit time 4.1667 clocks.
    "ack_min": 2 * BIT,            # inter-packet delay, 7.1.18.1
    "ack_max": 7.5 * BIT,          # the host's reply, measured at its port, 7.1.18.1
    "sof_tol": 0.0005 * FRAME,     # frame interval 1.000 ms +- 500 ns, table 7-9 (25 clocks)
    "edge_ns": 10.0 / 3 + 0.01,    # each edge to the ideal grid: what this firmware promises
    "next_edge_ns": 20.0 / 3 + 0.01,   # one edge to the next: what a 10 ns step allows.
                                   # USB's source limit (TDJ1) is 3.5 ns: NOT met.
}


def check_timing(dev):
    """The device model's measurements against the limits -> a summary."""
    per = dev.sof_periods()
    assert len(per) >= 20, len(per)
    assert all(abs(p - FRAME) <= LIMITS["sof_tol"] for p in per), sorted(set(per))
    assert set(dev.sof_frames) == {0}
    acks = dev.ack_turnaround
    assert acks, "no ACK was measured"
    assert all(LIMITS["ack_min"] <= a <= LIMITS["ack_max"] for a in acks), sorted(set(acks))
    assert all(g >= 2 * BIT for g in dev.host_gaps), sorted(set(dev.host_gaps))[:5]
    assert dev.edge_err_ns <= LIMITS["edge_ns"], dev.edge_err_ns
    assert dev.next_edge_err_ns <= LIMITS["next_edge_ns"], dev.next_edge_err_ns
    assert dev.host_eop_ns <= {160, 170}, dev.host_eop_ns
    return {"sof_period_clocks": sorted(set(per)), "sofs": len(dev.sof_frames),
            "ack_turnaround_clocks": (min(acks), max(acks)),
            "ack_turnaround_bits": (round(min(acks) / BIT, 2), round(max(acks) / BIT, 2)),
            "acks": len(acks), "edge_err_ns": round(dev.edge_err_ns, 2),
            "next_edge_err_ns": round(dev.next_edge_err_ns, 2),
            "host_eop_se0_ns": sorted(dev.host_eop_ns),
            "host_packet_gap_clocks_min": min(dev.host_gaps) if dev.host_gaps else None,
            "device_reply_bits": (round(min(dev.reply_delays) / BIT, 2),
                                  round(max(dev.reply_delays) / BIT, 2))}


async def usb_host_midi(b, fussy=False, seed=1, notes=TEST_NOTES, ep_in=1, sound=(0, 9),
                        host_lag=0, out=None):
    """Chronium hosts a simulated USB-MIDI keyboard on two pins: bus reset,
    enumeration (staged by the test, as the Mac would, one transaction per
    frame), then the chip polls the keyboard's bulk IN endpoint every 1 ms
    frame by itself, checks each packet's CRC-16 and ACKs it. Ten notes
    arrive in order, none twice; each note-on sets the I2S synth on engine
    2, and the pitch on the I2S pins is checked for the notes in `sound`.
    The device model measures the SOF period, the ACK turnaround and every
    transmit edge. Simulation only; untested on hardware."""
    from .more.i2s import Dac
    from .usbmididev import UsbMidiDevice, note_off, note_on
    from . import i2s_synth as S
    dev = UsbMidiDevice(DP, DM, seed=seed, fussy=fussy, ep_in=ep_in,
                        mps0=64 if fussy else 8)
    b.gpio(dev)
    b.monitor(dev)
    dac = b.monitor(Dac(BCLK, WS, DIN))
    b.usb_dev = dev
    await pins_for_amp(b)
    host = UsbMidiHost(b, log=(lambda s: print(s, file=out)) if out else (lambda s: None))
    info = await host.connect()
    assert info["device"] == dev.device and info["config"] == dev.config, info
    assert info["midi_in"] == (ep_in, 2, 64), info["midi_in"]
    assert info["product"] == "Simulated USB-MIDI keyboard", info["product"]
    assert dev.addr == host.addr and dev.configured == 1
    voice = Voice(b)
    await voice.start()
    await host.poll_start()
    for n in notes:
        dev.press(note_on(n, 100), note_off(n))
    want = [e for n in notes for e in (("on", n, 100), ("off", n, 0))]
    got, heard = [], {}
    for _ in range(40 * len(want)):
        if len(got) >= len(want):
            break
        await b.run(FRAME // 2 + host_lag)
        for ev in await host.poll():
            got.append(ev[:3])
            await voice.event(ev)
            k = sum(1 for e in got if e[0] == "on") - 1
            if ev[0] == "on" and k in sound:                 # listen to this note
                n0 = len(dac.words)
                await b.run(160 * S.FRAME_CLOCKS)            # 3.3 ms
                lefts = [v for c, v, _ in dac.words[n0:] if c == "L"][8:]
                heard[ev[1]] = S.tone_freq(lefts)
    await b.run(2 * FRAME)
    got += [e[:3] for e in await host.poll()]
    assert got == want, (got, want)
    assert [bytes(p) for p in dev.sent] == [p for n in notes for p in (note_on(n, 100), note_off(n))]
    assert not dev.errors, dev.errors[:6]
    assert not dac.errors, dac.errors[:4]
    for note, hz in heard.items():
        assert abs(hz - S.note_hz(note)) < 0.02 * S.note_hz(note), (note, hz)
    assert len(heard) == len(sound), heard
    res = check_timing(dev)
    res.update(host=dict(host.counts), device=dict(dev.stats),
               heard_hz={n: round(h, 1) for n, h in heard.items()},
               product=info["product"], resets=dev.resets, clocks=b.cycles)
    if fussy:
        st = dev.stats
        assert st["bad_crc"] >= 2 and st["lost_ack"] >= 2 and st["ep0_nak"] >= 4, st
        assert host.counts["repeat"] >= st["lost_ack"], (host.counts, st)
        assert host.counts["bad"] >= st["bad_crc"], (host.counts, st)
        lo, hi = res["device_reply_bits"]
        assert lo <= 2.2 and hi >= 6.2, (lo, hi)
    await host.poll_stop()
    b.usb_host_result = res
    return res


async def usb_host_midi_fussy(b):
    """The same against the fussy device: replies at the earliest (2 bit
    times) and the latest (6.5) allowed, its clock 0.25 % fast with 4 ns of
    jitter, 64-byte endpoint 0, data packets with a broken CRC-16 (not
    ACKed, sent again), ACKs it pretends to miss (the same DATA PID again:
    ACKed again and dropped by the Mac), NAKs before every endpoint 0 stage
    and between key events."""
    return await usb_host_midi(b, fussy=True, seed=5)


async def usb_host_midi_other_endpoint(b):
    """A keyboard whose MIDI IN endpoint is 2: the first enumeration finds
    it, the transmit program is built again for endpoint 2, and after a
    second bus reset the notes arrive."""
    return await usb_host_midi(b, seed=3, ep_in=2, notes=TEST_NOTES[:3], sound=(0,))


class HalfTrace:
    """A bench monitor that records D+ (bit 0) and D- (bit 1) twice per
    clock: a 100 MHz trace, which shows the half-clock edges."""

    half_clock = True

    def __init__(self):
        self.samples = []

    def step2(self, early, wires):
        for w in (early, wires):
            self.samples.append((w >> DP & 1) | (w >> DM & 1) << 1)


def sigrok_check(b=None, notes=TEST_NOTES[:2], export=None):
    """An independent reading of the bus: sigrok's usb_signalling and
    usb_packet decoders (full speed, the pinned libsigrokdecode commit, run
    by pemu/sigrok.py) decode a 100 MHz trace of D+ and D- from a whole run
    (reset, enumeration, `notes`). Every packet sigrok reports must equal,
    in order, the packets the device model saw and sent, and sigrok must
    report no sync, PID, CRC-5 or CRC-16 problem. -> a summary.
    `export`: a directory that gets the trace as a sigrok session file
    (trace.sr: uio0 = D+, uio1 = D-, 100 MHz) and judge.json (the decoder
    setup, every annotation of this run and the expected packets), for
    `sigrok_judge`, which runs the real sigrok-cli on it."""
    import asyncio
    from . import sigrok
    from .bench import ModelBench
    b = b or ModelBench()
    tr = b.monitor(HalfTrace())
    res = asyncio.run(usb_host_midi(b, notes=notes, sound=()))
    dev = b.usb_dev
    r = sigrok.decode("usb_signalling", tr.samples, {"dp": 0, "dm": 1}, 100_000_000,
                      {"signalling": "full-speed"},
                      stack=[("usb_packet", {"signalling": "full-speed"})])
    names = {a[0] for a in sigrok._load("usb_packet").annotations if a[0].startswith("packet-")}
    pkts = [d[1][0] for ss, es, name, kind, d in r if kind == "ann" and d[0] in names]
    bad = [(ss, d) for ss, es, name, kind, d in r if kind == "ann" and d[0] in
           ("sync-err", "crc5-err", "crc16-err", "packet-invalid", "error", "warning")]
    assert not bad, bad[:5]
    want = [describe_sigrok(p) for p in dev.wire_log]
    assert pkts == want, next(((i, a, w) for i, (a, w) in enumerate(zip(pkts, want)) if a != w),
                              (len(pkts), len(want)))
    if export:
        import json
        from . import sigrok_cli
        os.makedirs(export, exist_ok=True)
        sigrok_cli.write_sr(os.path.join(export, "trace.sr"), tr.samples, 100_000_000)
        entry = sigrok_cli.describe("usb_signalling", {"dp": 0, "dm": 1}, 100_000_000,
                                    {"signalling": "full-speed"},
                                    [("usb_packet", {"signalling": "full-speed"})])
        entry.update(rows=sigrok_cli.ann_rows(r), want=want, packet_classes=sorted(names))
        with open(os.path.join(export, "judge.json"), "w") as f:
            json.dump(entry, f)
    kinds = {}
    for t in pkts:
        kinds[t.split()[0]] = kinds.get(t.split()[0], 0) + 1
    return {"packets": len(pkts), "by_pid": kinds, "samples": len(tr.samples),
            "problems": len(bad), "timing": res}


def sigrok_judge(outdir, cli="sigrok-cli"):
    """The real sigrok-cli decodes OUTDIR/trace.sr: every annotation must
    equal the stand-in's (same samples, decoder, class and text), and its
    packets must be the expected ones. -> a summary; raises on a mismatch."""
    import json
    import subprocess
    from . import sigrok_cli
    with open(os.path.join(outdir, "judge.json")) as f:
        entry = json.load(f)
    rows, info = sigrok_cli.run_cli(entry, os.path.join(outdir, "trace.sr"), cli)
    assert info["rc"] == 0 and rows, info
    pkts = [r[4] for r in sorted(rows, key=lambda r: (r[0], r[1]))
            if r[2] == "usb_packet" and r[3] in entry["packet_classes"]]
    assert pkts == entry["want"], next(
        ((i, a, w) for i, (a, w) in enumerate(zip(pkts, entry["want"])) if a != w),
        (len(pkts), len(entry["want"])))
    key = lambda r: (r[2], r[0], r[1], r[3], r[4])
    same = sorted(map(tuple, rows), key=key) == sorted(map(tuple, entry["rows"]), key=key)
    ver = subprocess.run([cli, "--version"], capture_output=True, text=True).stdout.split("\n")[0]
    return {"sigrok_cli": ver, "packets": len(pkts), "annotations": len(rows),
            "all_annotations_equal_stand_in": same, "unparsed": info["unparsed"][:3]}


def describe_sigrok(pkt):
    """A packet in the words of sigrok's usb_packet decoder."""
    pid = pkt[0] & 15
    name = usb.PID_NAMES[pid]
    if pid == PID_SOF:
        return f"SOF {(pkt[1] | pkt[2] << 8) & 0x7FF}"
    if pid in (usb.PID_IN, usb.PID_OUT, usb.PID_SETUP):
        v = pkt[1] | pkt[2] << 8
        return f"{name} ADDR {v & 0x7F} EP {(v >> 7) & 15}"
    if pid in (usb.PID_DATA0, usb.PID_DATA1):
        return f"{name} [ " + "".join(f"{x:02X} " for x in pkt[1:-2]) + "]"
    return name


USBMIDI_SCENARIOS = [usb_host_midi, usb_host_midi_fussy, usb_host_midi_other_endpoint]


# ----- command line -----

def cmd_sim(args, out):
    import asyncio
    import json
    from .bench import ModelBench
    res = asyncio.run(usb_host_midi(ModelBench(), fussy=args.fussy, seed=args.seed, out=out))
    print(json.dumps(res, indent=1, default=str), file=out)
    print("GO (model against the device model; nothing here ran on a board)", file=out)
    return 0


def board_bench(port=None):
    """The bench API over the Basys 3's UART bridge (as audio_shield.py on
    branch audio-shield does it)."""
    from . import fpga
    from .hostapi import HostApi
    link = fpga.SerialLink(port)
    link.reset()
    chip = fpga.pemu_board.Pemu(link)
    chip.check()
    hz = link.clock_hz()
    if hz and abs(hz - CLK_HZ) > CLK_HZ * 0.003:
        print(f"warning: clock {hz} Hz, not 50 MHz: every USB time scales, so this cannot work",
              file=sys.stderr)
    b = fpga._Bench(chip)
    b.ram_read = HostApi.ram_read.__get__(b)

    async def ram_write(addr, words):
        chip.ram_write(addr, words)
    b.ram_write = ram_write
    return b


def cmd_board(args, out):
    """Play the amp from a USB-MIDI keyboard on JA8 (D+) and JA9 (D-)."""
    import asyncio
    import time
    log = lambda s: print(s, file=out, flush=True)
    b = board_bench(args.port)
    run = asyncio.run
    run(pins_for_amp(b))
    host = UsbMidiHost(b, reset_x=RESET_X_BOARD, settle_clocks=1_000_000, log=log)
    if args.what == "stop":
        run(host.stop(1 << BCLK | 1 << WS | 1 << DIN))
        run(b.write(A_CTRL2, 0))
        log("engines stopped, D+ and D- released")
        return 0
    if args.what == "sof":
        run(host.start())
        log(f"line state after the bus reset: {run(host.line_state())} (J = a full-speed device "
            "is attached; SE0 = nothing; K = low speed).\nSOF every 1 ms on JA8 (D+) / JA9 (D-). "
            "Nothing else is sent. `board stop` to end.")
        return 0
    try:
        info = run(host.connect())
    except UsbError as e:
        log(f"NO-GO: {e}\ncounts: {host.counts}\nline state now: {run(host.line_state())}")
        return 1
    log(f"enumerated: {info['product'] or '(no product string)'} "
        f"{info['vid_pid'][0]:04x}:{info['vid_pid'][1]:04x}, MIDI IN endpoint {info['midi_in'][0]} "
        f"({'bulk' if info['midi_in'][1] == 2 else 'interrupt'}, {info['midi_in'][2]} bytes), "
        f"{host.counts['transactions']} transactions, counts {host.counts}")
    voice = Voice(b, args.instrument)
    run(voice.start())
    run(host.poll_start())
    log("polling every 1 ms. Play. Keys 93-96 switch drum/triangle/pulse/square. Ctrl-C to stop.\n"
        "Chronium is the USB host on the wire (SOF, IN, CRC check, ACK) and makes every sample; "
        "the Mac enumerated, and maps each key event to a note.")
    t0, last = time.time(), 0
    try:
        while args.seconds is None or time.time() - t0 < args.seconds:
            for ev in run(host.poll()):
                log(f"{ev[3].hex(' ')}  {ev[0]} {ev[1]} {ev[2]}")
                run(voice.event(ev))
            c = host.counts
            if c["silent"] - last > 200:
                last = c["silent"]
                log(f"warning: the keyboard is not answering ({c['silent']} polls without a reply)")
    except KeyboardInterrupt:
        pass
    run(host.stop(1 << BCLK | 1 << WS | 1 << DIN))
    run(b.write(A_CTRL2, 0))
    log(f"stopped. counts: {host.counts}")
    return 0


def main(argv=None, out=sys.stdout):
    import argparse
    p = argparse.ArgumentParser(prog="python3 -m pemu.usbmidi")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("sim", help="the model against the simulated keyboard")
    sp.add_argument("--fussy", action="store_true")
    sp.add_argument("--seed", type=int, default=1)
    bp = sub.add_parser("board", help="the Basys 3: keyboard on JA8/JA9, amp on JA3/JA4/JA7")
    bp.add_argument("what", nargs="?", default="play", choices=["play", "sof", "stop"])
    bp.add_argument("--port")
    bp.add_argument("--instrument", default="square", choices=Voice.KINDS)
    bp.add_argument("--seconds", type=float)
    gp = sub.add_parser("sigrok", help="sigrok's USB decoders read a simulated run")
    gp.add_argument("--export", help="also write trace.sr and judge.json to this directory")
    gp.add_argument("--judge", help="run the real sigrok-cli on an exported directory")
    pp = sub.add_parser("program", help="print usb_host_tx.pasm")
    pp.add_argument("--addr", type=int, default=1)
    pp.add_argument("--endp", type=int, default=1)
    args = p.parse_args(argv)
    if args.cmd == "program":
        out.write(tx_program_source(args.addr, args.endp))
        return 0
    if args.cmd == "sigrok":
        import json
        res = sigrok_judge(args.judge) if args.judge else sigrok_check(export=args.export)
        print(json.dumps(res, indent=1, default=str), file=out)
        return 0 if res.get("all_annotations_equal_stand_in", True) else 1
    return cmd_sim(args, out) if args.cmd == "sim" else cmd_board(args, out)


if __name__ == "__main__":
    sys.exit(main())
