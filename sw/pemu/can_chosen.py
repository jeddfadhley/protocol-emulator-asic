"""CAN receive with chosen frames: a TI C2000 LaunchPad sends a declared frame
list, Chronium (sw/programs/can_rx.pasm) decodes and acknowledges each one.

    cd sw
    python3 -m pemu.can_chosen --dry                          # the model + a simulated sender
    python3 -m pemu.can_chosen --bus logic-level --peer-port /dev/cu.usbserial-XXXXB --bit <lock .bit> \\
        --peer-fw-image c2000_can_sender/image/can_sender.hex --note "HEAD <sha>"
    python3 -m pemu.can_chosen header > c2000_can_sender/frames.h   # the firmware's frame table

The sender is a LAUNCHXL-F28379D (TMS320F28379D, its CAN-A controller at
logic level: CANTXA on GPIO4, open-drain, CANRXA on GPIO5, BoosterPack J4
pins 36/35; the on-board transceiver is not used) running
sw/c2000_can_sender (written for this row, TI C2000Ware driverlib). Its frame
table is generated from --seed by `declared()` below and compiled in, so the
flashed image pins the frames. Commands over its SCI-A (the XDS100v2 virtual
COM port, 115200 8N1): 'L' lists the table, 'G' sends it once, 'S' prints
the error counters. The controller retransmits a frame until it is
acknowledged (automatic retransmission on); Chronium is the only other node, so
any missing ACK shows as a rise of the controller's transmit error counter
(TEC, +8 per ACK error) and as a repeated frame in Chronium's record.

Chronium side: can_rx at 500 kbit/s (CLKDIV 1, 50 clocks a bit at 50 MHz,
sample point 74 %), TXD = JA7 (pin 4), RXD = JC3 (pin 11). The bus (--bus)
is one wire, no transceivers, with the topology of the 14 Dec CAN rows
(pemu.can_peer --bus logic-level): each TX pin through a 1N5819 Schottky
diode (cathode at the TX pin, anodes joined = the bus), one pull-up from the
bus to 3.3 V, the bus to both RX pins. The pull-up here is 2.2 kOhm (14 Dec:
4.7 kOhm): a faster recessive edge. Off-spec: no differential physical
layer, outside ISO 11898-2. Setup and readback are pemu.can_peer's (setup_rx and the
packet-RAM readback of run_rx). can_rx is the receiver whose whole decoding
runs in the engine: hard sync and resync, destuffing, the CRC-15 check, the
CRC delimiter check and the ACK; the host only joins the pushed bits into
fields (pemu.can.rx_decode, which re-checks the CRC). can_rx_line does not
check the CRC delimiter (its documented accepted subset). Both are standard
(11-bit) data frames only, so the list has no extended or remote frames: the
controller would retransmit an unacknowledged frame for ever.

Run order: set up can_rx, wait for the bus to be idle, check the sender's
table ('L') equals the declared list, 'G', read the sender's lines until
"done", read Chronium's packet RAM, compare.

GO rule (run()): the sender's table equals the declared list; the sender
reports "done N" with N = the list length, no abort, TEC 0 at the start and
TEC never above 0 during the run (no transmit error, so no retransmission);
Chronium reported no can_rx error; and the frames Chronium decoded equal the
declared list exactly (IDs, DLC, data, order; none missing, none extra).

Exit status 0 = GO, 1 = NO-GO.
"""

import argparse
import random
import re
import sys
import time

from . import can, devbus
from .can_peer import RATES, RXD, TXD, fmt, setup_rx
from .model import A_CTRL, A_DMA0_ADDR

SEED = 20261214
N_FRAMES = 24
RATE = 500_000
GAP_US = 250                    # the sender's fixed gap after each acknowledged frame (firmware GAP_US)
FRAME_TIMEOUT_MS = 20           # the sender gives a frame up (abort) after this long unacknowledged

BUSES = {
    "logic-level": "logic-level wired-AND bench bus, no transceivers (two 1N5819 Schottky diodes, "
                   "2.2 kOhm pull-up to 3.3 V; the topology of the 14 Dec CAN rows, Siemens AP2921, "
                   "which used 4.7 kOhm): off-spec; outside ISO 11898-2 for any controller",
}

PEER = {
    "board": "TI LAUNCHXL-F28379D (TMS320F28379D CAN-A at logic level: GPIO4 CANTXA open-drain, "
             "GPIO5 CANRXA; on-board transceiver not used)",
    "fw": "sw/c2000_can_sender (written for this row; TI C2000Ware 5.02.00.00 driverlib, "
          "ti-cgt-c2000 25.11.1.LTS)",
    "licence": "ours (this repository); driverlib/device files BSD-3-Clause, Texas Instruments",
}


# ----- the declared frame list -----

def declared(seed=SEED, n=N_FRAMES):
    """The frame list for `seed`: standard data frames (id, data). Every DLC
    0-8 appears at least twice when n >= 18; IDs are distinct, in 0x000-0x7EF
    (0x7F0-0x7FF are not allowed by CAN 2.0A), with 0x000 and 0x7EF present;
    data is random or one of four stuff-heavy patterns."""
    rnd = random.Random(seed)
    dlcs = (list(range(9)) * 2)[:n] + [rnd.randint(0, 8) for _ in range(max(0, n - 18))]
    rnd.shuffle(dlcs)
    ids = rnd.sample(range(1, 0x7EF), n)
    if n >= 2:
        ids[rnd.randrange(n // 2)] = 0x000
        ids[n // 2 + rnd.randrange(n - n // 2)] = 0x7EF
    out = []
    for ident, dlc in zip(ids, dlcs):
        kind = rnd.choice(["rand", "rand", "rand", "zero", "ones", "alt", "count"])
        data = {"rand": lambda: rnd.randbytes(dlc), "zero": lambda: bytes(dlc),
                "ones": lambda: b"\xff" * dlc, "alt": lambda: bytes([0x55, 0xAA] * 4)[:dlc],
                "count": lambda: bytes(range(dlc))}[kind]()
        out.append((ident, data))
    return out


def header(frames, seed):
    """frames.h for the firmware."""
    rows = []
    for i, (ident, data) in enumerate(frames):
        d = list(data) + [0] * (8 - len(data))
        rows.append("    {0x%03X, %d, %s},  /* %2d: %s */" % (ident, len(data), ", ".join(f"0x{b:02X}" for b in d),
                                                         i, fmt((ident, data))))
    return ("/* Generated by `python3 -m pemu.can_chosen header --seed %d --frames %d`. Do not edit. */\n"
            "#ifndef FRAMES_H\n#define FRAMES_H\n#include <stdint.h>\n"
            "#define CHOSEN_SEED %dUL\n#define CHOSEN_N %d\n"
            "/* id, dlc, data[8] (bytes past the DLC are not sent) */\n"
            "static const uint16_t CHOSEN[CHOSEN_N][10] = {\n%s\n};\n#endif\n"
            % (seed, len(frames), seed, len(frames), "\n".join(rows)))


# ----- the sender's serial protocol -----

F_LINE = re.compile(r"^F\s+(\d+)\s+([0-9A-Fa-f]{3})\s+(\d)\s*([0-9A-Fa-f]*)\s*$")
DONE = re.compile(r"^done\s+(\d+)\s+tec_start=(\d+)\s+tec_max=(\d+)\s+tec_end=(\d+)\s+rec_end=(\d+)"
                  r"\s+abort=(-?\d+)")


def parse_list(lines):
    """'F k III D HEX' lines -> [(id, data)] in k order; None if malformed."""
    out = {}
    for ln in lines:
        m = F_LINE.match(ln.strip())
        if m:
            data = bytes.fromhex(m.group(4))
            if len(data) != int(m.group(3)):
                return None
            out[int(m.group(1))] = (int(m.group(2), 16), data)
    return [out[k] for k in sorted(out)] if sorted(out) == list(range(len(out))) else None


def parse_done(line):
    m = DONE.match(line.strip())
    if not m:
        return None
    k = ["sent", "tec_start", "tec_max", "tec_end", "rec_end", "abort"]
    return dict(zip(k, (int(x) for x in m.groups())))


class C2000Peer:
    """The LaunchPad over its SCI-A virtual COM port (or any serial port on
    SCI-A/SCI-B: the firmware answers on both)."""

    def __init__(self, lines):
        self.lines = lines          # pemu.peer.SerialLines
        self.transcript = lines.transcript

    def _cmd(self, c):
        self.lines.ser.write(c.encode())
        self.transcript.append(f">>> {c}")

    def _until(self, pat, timeout):
        got = []
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            ln = self.lines.readline(max(0.05, timeout - (time.monotonic() - t0)))
            if ln is None:
                break
            got.append(ln)
            if re.match(pat, ln.strip()):
                return got, ln
        return got, None

    def table(self):
        self.lines.drain(0.3)        # the boot banner, if the board was just reset
        self._cmd("L")
        got, end = self._until(r"^end\s+\d+", 3.0)
        return parse_list(got) if end else None

    def go(self, n):
        self._cmd("G")
        timeout = 2.0 + n * (FRAME_TIMEOUT_MS + 1) / 1e3
        got, end = self._until(r"^done\b", timeout)
        return (parse_done(end) if end else None), got

    def close(self):
        self.lines.close()


# ----- --dry: the model and a simulated sender -----

class ModelChip:
    """The register interface of pemu_board.Pemu, on the Python model (sync)."""

    def __init__(self, bench):
        self.b = bench

    def write(self, addr, *values):
        for v in values:
            self.b._cycle(we=True, addr=addr, wdata=v)

    def read(self, addr):
        self.b._cycle(pre=True, addr=addr)
        r = self.b._cycle(re=True, addr=addr)
        self.b._cycle(rc=True, addr=addr)
        return r

    def ram_read(self, addr, n):
        from .model import A_RAM_ADDR, A_RAM_DATA
        self.write(A_RAM_ADDR, addr)
        return [self.read(A_RAM_DATA) for _ in range(n)]

    def sleep(self, seconds):
        """Model time passes; capped at 200 us (the host's waits here are idle bus time only,
        and the Python model runs about 70 000 clocks a second)."""
        for _ in range(min(round(seconds * 50e6), 10_000)):
            self.b._cycle()


class RetransmittingSender:
    """A CAN controller with automatic retransmission, as the C2000's DCAN:
    it sends each frame, and resends it after an ACK error (error flag, error
    delimiter, intermission) until it is acknowledged or `timeout_bits` pass;
    TEC +8 per ACK error, -1 per frame sent. Wired-AND with Chronium's TXD
    on ui_in[RXD - 8]. `ignore_ack` = {frame index: attempts}: the sender
    misses Chronium's ACK on that many first attempts (a fault, to show the
    GO rule catching a repeat). Bit time `bit` clocks, sample point `sp`.
    `rise`: the bus's recessive edge (pull-up R x bus C) as a delay in clocks
    before a released bus reads 1 at both receivers; the dominant edge is
    driven through a diode and taken as immediate."""

    def __init__(self, frames, bit, gap_bits, sp=0.8, lead=200, ignore_ack=None, timeout_bits=10_000,
                 rise=0):
        self.frames, self.B, self.gap, self.sp = list(frames), bit, gap_bits, sp
        self.rise = rise                # clocks from release until the pulled-up bus reads recessive
        self.last_low = -10 ** 9
        self.ignore = dict(ignore_ack or {})
        self.timeout_bits = timeout_bits
        self.t, self.k, self.start = 0, 0, float(lead)
        self.tec = self.tec_max = 0
        self.attempts = [0] * len(self.frames)
        self.abort = -1
        self.log = []
        self._load()

    def _load(self):
        if self.k >= len(self.frames) or self.abort >= 0:
            self.levels = None
            return
        ident, data = self.frames[self.k]
        body = can.stuff(can.frame_fields(ident, data))
        self.ack_idx = len(body) + 1
        self.levels = body + [1, 1, 1] + [1] * 7 + [1] * 3
        self.next_sample = 0
        self.acked = None
        if self.attempts[self.k] == 0:
            self.first_start = self.start
        self.attempts[self.k] += 1

    def step(self, wires):
        t = self.t
        self.t += 1
        txd = (wires >> TXD) & 1
        if self.levels is None:
            if txd == 0:
                self.last_low = t
            return int(txd == 1 and t - self.last_low >= self.rise)
        k = int((t - self.start) // self.B) if t >= self.start else -1
        level = self.levels[k] if 0 <= k < len(self.levels) else 1
        bus = level & txd
        if bus == 0:
            self.last_low = t
        elif t - self.last_low < self.rise:
            bus = 0
        if k >= 0 and self.next_sample < len(self.levels) and \
                t >= self.start + (self.next_sample + self.sp) * self.B:
            i = self.next_sample
            self.next_sample += 1
            if i == self.ack_idx:
                seen = bus == 0
                if seen and self.ignore.get(self.k, 0) > 0:
                    self.ignore[self.k] -= 1
                    seen = False
                self.acked = seen
                if not seen:            # ACK error: error flag from the next bit, then the delimiter
                    self.levels = self.levels[:i + 1] + [0] * 6 + [1] * 8 + [1] * 3
        if k >= len(self.levels):
            end = self.start + len(self.levels) * self.B
            if self.acked:
                self.tec = max(0, self.tec - 1)
                self.log.append(f"T {self.k} {self.frames[self.k][0]:03X} {len(self.frames[self.k][1])} "
                                f"attempts={self.attempts[self.k]} tec={self.tec}")
                self.k += 1
                self.start = end + self.gap * self.B
            else:
                self.tec = min(255, self.tec + 8)
                self.tec_max = max(self.tec_max, self.tec)
                self.start = end
                if end - self.first_start > self.timeout_bits * self.B:
                    self.abort = self.k
                    self.log.append(f"abort {self.k} tec={self.tec}")
            self._load()
        return bus

    @property
    def done(self):
        return self.levels is None


class SimC2000:
    """The firmware's 'L'/'G' protocol, played on the model: 'G' runs the
    model until the simulated sender has finished."""

    def __init__(self, chip, frames, ignore_ack=None, sp=0.8, rise_ns=0):
        self.chip, self.frames = chip, list(frames)
        self.rise = round(rise_ns * 50e-3)
        self.ignore, self.sp = ignore_ack, sp
        self.transcript = []

    def table(self):
        self.transcript.append(">>> L")
        lines = [f"F {i} {f[0]:03X} {len(f[1])} {f[1].hex().upper()}" for i, f in enumerate(self.frames)]
        lines.append(f"end {len(self.frames)}")
        self.transcript += lines
        return parse_list(lines)

    def go(self, n):
        self.transcript.append(">>> G")
        b = self.chip.b
        bit = 50e6 / RATE
        src = RetransmittingSender(self.frames, bit, GAP_US * 1e-6 * RATE, sp=self.sp,
                                   ignore_ack=self.ignore, timeout_bits=FRAME_TIMEOUT_MS * 1e-3 * RATE,
                                   rise=self.rise)
        b.ui(src, RXD - 8)
        while not src.done:
            b._cycle()
        for _ in range(int(20 * bit)):
            b._cycle()
        b.ui_devs.remove((src, RXD - 8))
        sent = src.k if src.abort < 0 else src.abort
        done = (f"done {sent} tec_start=0 tec_max={src.tec_max} tec_end={src.tec} rec_end=0 "
                f"abort={src.abort}")
        lines = src.log + [done]
        self.transcript += lines
        return parse_done(done), lines

    def close(self):
        pass


# ----- the run -----

def run(chip, link, ev, peer_obj, frames, seed):
    n = len(frames)
    want = [fmt(f) for f in frames]
    res = {"rate": RATE, "seed": seed, "frames": want, "gap_us": GAP_US, "frame_timeout_ms": FRAME_TIMEOUT_MS}
    setup_rx(chip, RATES[RATE][1])
    sleep = devbus.sleeper(link)
    sleep(0.02)                                     # can_rx waits for 10 recessive bits first
    res["rx_ptr_before"] = chip.read(A_DMA0_ADDR) & 0x3FF     # (a read: every setup write has landed)
    table = peer_obj.table()
    res["peer_table"] = [fmt(f) for f in table] if table is not None else None
    res["table_ok"] = table == frames
    ev.log(f"sender's table: {'equals the declared list' if res['table_ok'] else 'DIFFERS from the declared list' if table else 'no answer to L'} "
           f"({len(table) if table else 0} frames)")
    if not res["table_ok"]:
        raise RuntimeError("the sender's frame table is not the declared list (wrong image or port); "
                           "nothing was sent")
    ev.log(f"G: the sender sends {n} frames, {GAP_US} us apart")
    done, lines = peer_obj.go(n)
    res["peer_done"] = done
    for ln in lines:
        ev.log(f"  sender: {ln}")
    sleep(0.01)
    addr = chip.read(A_DMA0_ADDR) & 0x3FF
    words = chip.ram_read(0, addr) if addr else []
    chip.write(A_CTRL, 0)
    got = []
    for fw in can.rx_split(words):
        try:
            i, d, _ = can.rx_decode(fw)
            got.append({"frame": fmt((i, d)), "status": fw[-1], "ok": True})
        except can.CanError as e:
            got.append({"frame": None, "status": fw[-1], "ok": False, "error": str(e)})
    dec = [g["frame"] for g in got if g["ok"]]
    res.update(words=words, received=got)
    res["errors_reported"] = sum(not g["ok"] for g in got)
    res["decoded"] = len(dec)
    res["missing"] = sum(w not in dec for w in want)
    res["extra"] = max(0, len(dec) - n + res["missing"])
    res["repeated"] = len(dec) - len(set(dec))
    res["order_ok"] = dec == want
    d = done or {}
    res["peer_sent"] = d.get("sent", -1)
    res["peer_abort"] = d.get("abort", -2)
    res["peer_tec_start"] = d.get("tec_start", -1)
    res["peer_tec_max"] = d.get("tec_max", -1)
    res["go"] = bool(res["table_ok"] and done is not None and res["peer_sent"] == n and res["peer_abort"] == -1
                     and res["peer_tec_start"] == 0 and res["peer_tec_max"] == 0
                     and res["errors_reported"] == 0 and res["order_ok"])
    sender = ("no done line" if done is None else
              f"done {d['sent']}, abort {d['abort']}, TEC start {d['tec_start']} "
              f"max {d['tec_max']} end {d['tec_end']}")
    ev.log(f"sender: {sender}")
    ev.log(f"Chronium decoded {len(dec)} frames: {res['missing']} missing, {res['extra']} extra, "
           f"{res['repeated']} repeated, {res['errors_reported']} with an error; "
           f"order {'same as declared' if res['order_ok'] else 'DIFFERENT'}")
    for g in got:
        ev.log(f"  received {g['frame'] or '(error ' + g.get('error', '') + ')'}")
    ev.limit("sender frames sent ('done N')", n, n, "", "the GO rule", ["result", "peer_sent"])
    ev.limit("sender aborted frame (-1 = none)", -1, -1, "", "the GO rule", ["result", "peer_abort"])
    ev.limit("sender TEC at the start", 0, 0, "", "the GO rule", ["result", "peer_tec_start"])
    ev.limit("sender TEC maximum during the run (+8 per ACK error)", 0, 0, "",
             "ISO 11898-1 fault confinement: a transmitter adds 8 per error", ["result", "peer_tec_max"])
    ev.limit("frames missing", 0, 0, "", "the GO rule", ["result", "missing"])
    ev.limit("frames extra (incl. repeats)", 0, 0, "", "the GO rule", ["result", "extra"])
    ev.limit("frames with an error reported by can_rx", 0, 0, "", "the GO rule", ["result", "errors_reported"])
    return res


def main(argv=None, link=None, out=None):
    out = out or sys.stdout
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["header"]:
        p = argparse.ArgumentParser(prog="python3 -m pemu.can_chosen header")
        p.add_argument("--seed", type=int, default=SEED)
        p.add_argument("--frames", type=int, default=N_FRAMES)
        a = p.parse_args(argv[1:])
        out.write(header(declared(a.seed, a.frames), a.seed))
        return 0
    p = argparse.ArgumentParser(prog="python3 -m pemu.can_chosen", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--seed", type=int, default=SEED, help="the frame list's seed (must match the firmware)")
    p.add_argument("--frames", type=int, default=N_FRAMES)
    p.add_argument("--bus", choices=tuple(BUSES), default="logic-level",
                   help="the one-wire bench bus as wired (README.md in sw/c2000_can_sender)")
    p.add_argument("--peer-port", help="the LaunchPad's serial port (XDS100v2 UART = the second "
                                       "/dev/cu.usbserial-*, or a USB-UART on SCI-B)")
    p.add_argument("--peer-fw-image", help="the flashed .out: its SHA-256 goes into the witness")
    p.add_argument("--peer-fw-sha", help="SHA-256 of the flashed image, if the file is not at hand")
    p.add_argument("--note", action="append", default=[], help="a line for the witness's notes; repeat")
    p.add_argument("--dry", action="store_true", help="run on the Python model with a simulated sender")
    p.add_argument("--dry-miss-ack", type=int, action="append", default=[], metavar="K",
                   help="with --dry: the simulated sender misses Chronium's ACK once on frame K (a fault)")
    p.add_argument("--dry-sp", type=float, default=0.8, help="with --dry: the sender's sample point")
    p.add_argument("--dry-rise-ns", type=float, default=0.0,
                   help="with --dry: the bus's recessive-edge delay (pull-up x bus capacitance; e.g. 550 for "
                        "2.2 kOhm and 300 pF to the 2.0 V threshold)")
    a = p.parse_args(argv)
    frames = declared(a.seed, a.frames)
    if a.dry:
        from .bench import ModelBench
        if not a.out:
            import tempfile
            a.out = tempfile.mkdtemp(prefix="can-chosen-dry-")
        bench = ModelBench()
        bench.ui_drive |= 1 << (RXD - 8)        # the bus idles recessive (its pull-up)
        lk = chip = ModelChip(bench)
        peer_obj = SimC2000(chip, frames, {k: 1 for k in a.dry_miss_ack}, a.dry_sp, a.dry_rise_ns)
    else:
        if not a.peer_port:
            raise SystemExit("--peer-port: the LaunchPad's serial port (or --dry)")
        from . import peer
        lk = devbus.connect(a, link)
        peer_obj = C2000Peer(peer.SerialLines(a.peer_port))
    title = "CAN receive by Chronium <- chosen frames from a TI C2000 (LAUNCHXL-F28379D)"
    ev = devbus.Evidence("can_chosen", out, argv, a.out, a.bit, title + (" [DRY: model]" if a.dry else ""),
                         "CAN peer: " + BUSES[a.bus])
    sha = None
    if a.peer_fw_image:
        sha = devbus.sha256_file(a.peer_fw_image)
    elif a.peer_fw_sha:
        sha = a.peer_fw_sha.strip().lower()
    ev.data["peer"] = dict(PEER, image_sha256=sha, written_by_us=True, simulated=a.dry)
    ev.notes.append("DRY RUN on the Python model with a simulated retransmitting CAN sender: not a "
                    "real-device result." if a.dry else
                    f"Peer: {PEER['board']}, running {PEER['fw']}. Image SHA-256 {sha or 'NOT GIVEN'}.")
    ev.notes.append("CAN bus: " + BUSES[a.bus] + (f"; simulated as a wired-AND whose recessive edge lags "
                                                  f"{a.dry_rise_ns:g} ns" if a.dry else "") + ".")
    ev.data["bus"] = {"mode": a.bus, "label": BUSES[a.bus]}
    ev.notes += a.note
    try:
        if a.dry:
            hz = 50_000_000
            ev.data["board"] = {"port": None, "clock_hz": None, "chip_id": None, "version": None}
        else:
            chip = devbus.open_chip(lk)
            hz = ev.board(lk, chip)
        ev.log(f"{len(frames)} declared standard data frames, seed {a.seed}, {RATE / 1e3:g} kbit/s; "
               f"Chronium can_rx, TXD JA7 (pin 4), RXD JC3 (pin 11), clock {hz / 1e6:g} MHz")
        res = run(chip, lk, ev, peer_obj, frames, a.seed)
    except (RuntimeError, devbus.BusError) as e:
        ev.log(f"NO-GO: {e}")
        ev.texts.append(("logs/peer.txt", "\n".join(peer_obj.transcript) + "\n"))
        ev.save(result={"go": False, "error": str(e), "seed": a.seed, "frames": [fmt(f) for f in frames]})
        return 1
    finally:
        peer_obj.close()
    ev.texts.append(("logs/peer.txt", "\n".join(peer_obj.transcript) + "\n"))
    ev.log(("GO" if res["go"] else "NO-GO") + f": CAN receive, {len(frames)} chosen frames from the C2000"
           + (" [DRY: model]" if a.dry else ""))
    ev.save(result=res)
    return 0 if res["go"] else 1


if __name__ == "__main__":
    sys.exit(main())
