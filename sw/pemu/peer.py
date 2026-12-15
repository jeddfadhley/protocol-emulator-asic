"""The other end of a real-hardware TX/RX test (docs/board-txrx.md).

Every peer runs established open-source firmware written by other people,
flashed unmodified at a pinned version; only build-time board and pin
options are allowed. Nothing here runs on the peer. This module records
which peer and which firmware took part (the witness's `peer` record),
reads the peer's USB serial output line by line, and attaches an optional
sigrok capture of the wire as an independent third record.

    --peer-board "Raspberry Pi Pico"         the board on the other end
    --peer-fw NAME --peer-fw-url URL --peer-fw-version TAG@COMMIT
    --peer-fw-image FILE.uf2                 hashed (SHA-256) into the witness
    --peer-fw-sha HEX                        or give the SHA-256 directly
    --capture FILE.sr --capture-P SPEC       a sigrok-cli capture of the run
    --note TEXT                              a line for the witness's notes

The defaults are the pinned choices of the peer-firmware research
(11 Dec 2026). A run without the image's SHA-256 still runs, and says in
its log and notes that the flashed image is not tied to the run.
"""

import hashlib
import os
import time

# Pinned peer firmware (research of 11 Dec 2026). "version" is tag @ commit.
PEERS = {
    "spi_slave": {
        "board": "Raspberry Pi Pico (RP2040)",
        "fw": "raspberrypi/pico-examples spi/spi_master_slave/spi_slave",
        "url": "https://github.com/raspberrypi/pico-examples/tree/sdk-2.3.1/spi/spi_master_slave/spi_slave",
        "version": "sdk-2.3.1 @ 0d62f75, built with pico-sdk 2.3.1, PICO_BOARD=pico",
        "licence": "BSD-3-Clause, Raspberry Pi Ltd (Michael Stoops)",
    },
    "spi_master": {
        "board": "Raspberry Pi Pico (RP2040)",
        "fw": "raspberrypi/pico-examples spi/spi_master_slave/spi_master",
        "url": "https://github.com/raspberrypi/pico-examples/tree/sdk-2.3.1/spi/spi_master_slave/spi_master",
        "version": "sdk-2.3.1 @ 0d62f75, built with pico-sdk 2.3.1, PICO_BOARD=pico",
        "licence": "BSD-3-Clause, Raspberry Pi Ltd (Michael Stoops)",
    },
    "can": {
        "board": "Raspberry Pi Pico (RP2040)",
        "fw": "Klipper USB to CAN bus bridge (includes can2040)",
        "url": "https://github.com/Klipper3d/klipper (can2040: https://github.com/KevinOConnor/can2040)",
        "version": "Klipper v0.14.0 @ c9559fa, can2040 v1.7.0 @ 90515f5",
        "licence": "GPL-3.0, Kevin O'Connor",
    },
    "ps2": {
        "board": "Raspberry Pi Pico (RP2040) + a USB keyboard on OTG",
        "fw": "No0ne/ps2x2pico",
        "url": "https://github.com/No0ne/ps2x2pico/releases/tag/2.1",
        "version": "2.1 (release ps2x2pico.uf2, 15 Dec 2024)",
        "licence": "MIT, No0ne",
    },
    "ps2_stm32": {
        "board": "STM32F103C8 \"Blue Pill\" (STM32duino core)",
        "fw": "Harvie/ps2dev example ps2_keyboard, unmodified (types '1' once a second; answers "
              "ED, FF, F2); PS2dev keyboard(3, 2): CLK Arduino pin 3, DATA pin 2",
        "url": "https://github.com/Harvie/ps2dev/tree/v0.0.4/examples/ps2_keyboard",
        "version": "ps2dev v0.0.4 @ 15cb56c; STM32duino Arduino_Core_STM32 3.1.0 (library marked "
                   "architectures=avr: builds with a warning, check on the bench)",
        "licence": "MIT, Harvie (Tomas Mudrunka)",
    },
    "uart": {
        "board": "Raspberry Pi Pico (RP2040)",
        "fw": "raspberrypi/debugprobe (debugprobe_on_pico.uf2)",
        "url": "https://github.com/raspberrypi/debugprobe/releases/tag/debugprobe-v2.3.1",
        "version": "debugprobe-v2.3.1 (29 May 2026)",
        "licence": "MIT, Raspberry Pi Ltd",
    },
    "swd": {
        "board": "Raspberry Pi Pico (RP2040): its own SWD port is the target",
        "fw": "any (the debug port does not depend on the firmware; e.g. pico-examples blink)",
        "url": "https://github.com/raspberrypi/pico-examples",
        "version": "not relevant to the test",
        "licence": "n/a",
    },
    "swd_stm32": {
        "board": "STM32F103C8 \"Blue Pill\" (record the chip marking: clones are common)",
        "fw": "any (the SW-DP does not depend on the firmware)",
        "url": "n/a",
        "version": "not relevant to the test",
        "licence": "n/a",
    },
    "can_stm32": {
        "board": "STM32F103C8 \"Blue Pill\" (bxCAN) + SN65HVD230-type 3.3 V transceiver",
        "fw": "pazi88/STM32_CAN example Read (STM32duino core), unmodified: CAN1 on PA11/PA12, 500 kbit/s, "
              "frames printed on Serial (USART1 PA9, 115200)",
        "url": "https://github.com/pazi88/STM32_CAN/tree/3fe2247/examples/Read",
        "version": "STM32_CAN @ 3fe2247 (12 Jun 2025), STM32duino Arduino_Core_STM32 3.1.0",
        "licence": "GPL-3.0, pazi88 (library); Arduino_Core_STM32: STMicroelectronics and contributors",
    },
    "uart_xiao": {
        "board": "Seeed XIAO RP2040",
        "fw": "raspberrypi/debugprobe (debugprobe_on_pico.uf2): UART TX on GP4 = XIAO D9",
        "url": "https://github.com/raspberrypi/debugprobe/releases/tag/debugprobe-v2.3.1",
        "version": "debugprobe-v2.3.1 (29 May 2026)",
        "licence": "MIT, Raspberry Pi Ltd",
    },
    "jtag": {
        "board": "STM32F103C8 \"Blue Pill\" (record the chip marking: clones are common)",
        "fw": "any stock firmware (the TAP does not depend on it)",
        "url": "n/a",
        "version": "not relevant to the test",
        "licence": "n/a",
    },
}


def add_args(p, row):
    d = PEERS[row]
    g = p.add_argument_group("peer (recorded in the witness; docs/board-txrx.md)")
    g.add_argument("--peer-board", default=d["board"])
    g.add_argument("--peer-fw", default=d["fw"], help="peer firmware project")
    g.add_argument("--peer-fw-url", default=d["url"])
    g.add_argument("--peer-fw-version", default=d["version"], help="tag @ commit")
    g.add_argument("--peer-fw-image", help="the flashed image (.uf2/.bin/.elf): its SHA-256 is recorded")
    g.add_argument("--peer-fw-sha", help="SHA-256 of the flashed image, if the file is not at hand")
    g.add_argument("--peer-port", help="the peer's USB serial port (default: the first /dev/cu.usbmodem*)")
    g.add_argument("--note", action="append", default=[], help="a line for the witness's notes; repeat")
    c = p.add_argument_group("optional wire capture (sigrok-pico on a second Pico, or any sigrok device)")
    c.add_argument("--capture", help="a sigrok session file (.sr) recorded during this run")
    c.add_argument("--capture-P", help="sigrok-cli -P decoder spec (channel names as in the capture)")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def record(ev, a, row, extra=None):
    """Put the peer record into run.json and the notes; return it."""
    d = PEERS[row]
    sha, image = None, None
    if getattr(a, "peer_fw_image", None):
        sha, image = sha256_file(a.peer_fw_image), os.path.basename(a.peer_fw_image)
    elif getattr(a, "peer_fw_sha", None):
        sha = a.peer_fw_sha.strip().lower()
    rec = {"board": a.peer_board, "firmware": a.peer_fw, "url": a.peer_fw_url,
           "version": a.peer_fw_version, "licence": d["licence"], "image": image,
           "image_sha256": sha, "modified": False, "written_by_us": False}
    rec.update(extra or {})
    # Fields left at this row's built-in default (the board the tool was written for) were
    # not given on the command line: say so, so a default can never pass as the peer used.
    keys = {"board": "board", "firmware": "fw", "url": "url", "version": "version"}
    rec["defaults_used"] = [k for k, dk in keys.items() if rec.get(k) == d[dk]]
    ev.data["peer"] = rec
    if rec["defaults_used"]:
        warn = (f"peer {', '.join(rec['defaults_used'])}: the tool's built-in default for this row, "
                "NOT given for this run; it may not describe the peer actually used (see --note)")
        ev.log("note: " + warn)
        ev.notes.append("Caution: " + warn + ".")
    ev.log(f"peer: {rec['board']}; firmware {rec['firmware']} {rec['version']} ({rec['url']}), "
           f"unmodified; image SHA-256 {sha or 'NOT GIVEN'}")
    ev.notes.append(f"Peer: {rec['board']}, running {rec['firmware']} {rec['version']} "
                    f"({rec['licence']}; {rec['url']}), flashed unmodified. "
                    + (f"Image SHA-256 {sha}." if sha else
                       "The flashed image's SHA-256 was not given, so the run is not tied to an image."))
    for n in getattr(a, "note", None) or ():
        ev.notes.append(n)
    return rec


def attach_capture(ev, a, classes=None, want=None, cli="sigrok-cli"):
    """Attach --capture: judged against `want` (texts of `classes`) when the
    tool knows what the wire should carry, else kept with its decode only."""
    if not getattr(a, "capture", None):
        return None
    if not a.capture_P:
        ev.log("note: --capture given without --capture-P: the capture is not attached")
        return None
    import shutil
    if shutil.which(cli) is None:
        ev.log(f"note: {cli} not found: the capture is not attached (decode it later with sigrok-cli)")
        ev.notes.append(f"A capture ({os.path.basename(a.capture)}) was made but not attached: no {cli}.")
        return None
    cap = {"src": a.capture, "P": a.capture_P, "A": ",".join(x.split(":")[0] for x in a.capture_P.split(",")),
           "classes": classes or [], "want": want or [],
           "note": "sigrok capture of the wire, recorded on a separate logic analyser during the run"}
    if classes is None:
        cap["note"] += "; kept as a record only (not judged by this tool)"
    ev.captures.append(cap)
    ev.log(f"capture {os.path.basename(a.capture)} attached (decoder {a.capture_P})")
    return cap


def find_port(port=None):
    if port:
        return port
    import glob
    ports = sorted(glob.glob("/dev/cu.usbmodem*"))
    if not ports:
        raise RuntimeError("no /dev/cu.usbmodem* port: plug in the peer, or give --peer-port")
    return ports[0]


class SerialLines:
    """Lines from the peer's USB serial port (pyserial), with a transcript."""

    def __init__(self, port, baud=115200, ser=None):
        if ser is None:
            import serial
            ser = serial.Serial(port, baud, timeout=0.1)
        self.ser = ser
        self.buf = b""
        self.transcript = []

    def readline(self, timeout=5.0):
        t0 = time.monotonic()
        while b"\n" not in self.buf:
            c = self.ser.read(256)
            if c:
                self.buf += c
            elif time.monotonic() - t0 > timeout:
                return None
        line, _, self.buf = self.buf.partition(b"\n")
        text = line.decode(errors="replace").rstrip("\r")
        self.transcript.append(text)
        return text

    def drain(self, quiet=0.3):
        """Read and keep whatever is waiting (until `quiet` s of silence)."""
        while self.readline(quiet) is not None:
            pass

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass


def save_transcript(ev, lines, rel="logs/peer.txt"):
    if lines is not None:
        ev.texts.append((rel, "\n".join(getattr(lines, "transcript", [])) + "\n"))
