"""Chronium as a PS/2 host against a PS/2 keyboard (a real one, or an
emulator running unmodified open-source firmware).

    cd sw
    python3 -m pemu.ps2_peer --bit pemu_basys3.bit                 # ps2dev example: '1' every second
    python3 -m pemu.ps2_peer --text chronium                      # a real keyboard / ps2x2pico: type it

Wiring (docs/board-txrx.md, row PS/2): DATA <-> JA3 (Chronium pin 2), CLK
<-> JA4 (pin 3), each with a 4.7 kOhm pull-up to 3.3 V (JA6), GND <- JA5.
Both lines are open drain. 3.3 V only: a 5 V keyboard needs a level shifter
(BSS138 type) between it and the Basys 3.

Chronium runs sw/programs/ps2_host.pasm (unchanged; 1 us ticks, CLKDIV 49);
every frame it receives goes into the packet RAM by DMA, and the host
pushes the bytes it sends.

Steps:
  1. listen for --seconds: decode every frame (start 0, odd parity, stop 1).
     With --text, the make codes (scan code set 2) must spell the text,
     each released (F0 + code). Without it the peer is the ps2dev example
     ps2_keyboard, which types '1' (make 0x16, break F0 16) once a second:
     every code must be 16 or F0, in make/break pairs, at least
     --seconds - 1 of them;
  2. 0xED (set LEDs): line ACK, then 0xFA; the LED byte (--leds, default
     0x02 = Num Lock): line ACK, 0xFA;
  3. 0xFF (reset): line ACK, 0xFA, then 0xAA (self-test passed).
  4. 0xF2 (identify): line ACK, 0xFA, 0xAB, 0x83 (a keyboard).

Exit status 0 = GO (every step as above, no parity or framing error),
1 = NO-GO.
"""

import argparse
import sys

from . import devbus, peer
from .host import EngineConfig, ctrl, setup_writes
from .model import A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_PIN_CLR, A_PIN_OE, R_FIFO, engine_base
from .periph_ext import odd_parity
from .scenarios import program

DATA, CLK = 2, 3                 # JA3, JA4
DIV = 49                         # 1 us ticks at 50 MHz
SET2 = dict(zip("abcdefghijklmnopqrstuvwxyz0123456789 ",
                [0x1C, 0x32, 0x21, 0x23, 0x24, 0x2B, 0x34, 0x33, 0x43, 0x3B, 0x42, 0x4B, 0x3A,
                 0x31, 0x44, 0x4D, 0x15, 0x2D, 0x1B, 0x2C, 0x3C, 0x2A, 0x1D, 0x22, 0x35, 0x1A,
                 0x45, 0x16, 0x1E, 0x26, 0x25, 0x2E, 0x36, 0x3D, 0x3E, 0x46, 0x29]))


def tx_word(byte):
    return (~(byte | odd_parity(byte) << 8 | 1 << 9) & 0x3FF) | 0x8000


def decode(word):
    """ps2_host word -> ('ACK'|'NAK', None) for a send result, or (byte, ok)."""
    if word & 0x7FE0 == 0:
        return ("NAK" if word & 0x8000 else "ACK"), None
    byte = (word >> 6) & 0xFF
    ok = (word >> 5) & 1 == 0 and word >> 15 == 1 and (word >> 14) & 1 == odd_parity(byte)
    return byte, ok


class Ps2:
    def __init__(self, chip, link, div=DIV):
        self.chip, self.link = chip, link
        self.sleep = devbus.sleeper(link)
        self.scale = (div + 1) / (DIV + 1)               # 1 on the board; faster on the model
        cfg = EngineConfig(clkdiv=div, in_base=DATA, out_base=DATA, set_base=DATA, set_count=2,
                           jmp_pin=CLK, out_right=True, in_right=True, timeout=15000)
        chip.write(A_CTRL, 0)
        chip.write(A_PIN_CLR, 1 << DATA | 1 << CLK)      # open drain: PIN_OUT 0, directions by the program
        chip.write(A_PIN_OE, 0)
        for a_, v in setup_writes(0, program("ps2_host"), 0, cfg):
            chip.write(a_, v)
        chip.write(A_DMA0_ADDR, 0x8000)
        chip.write(A_DMA0_COUNT, 1000)
        chip.write(A_CTRL, ctrl(enable=1, restart=1, flush=1))
        self.taken = 0
        self.words = []

    def poll(self):
        n = self.chip.read(A_DMA0_ADDR) & 0x3FF
        if n > self.taken:
            new = self.chip.ram_read(self.taken, n - self.taken)
            new = [new] if isinstance(new, int) else list(new)
            self.words += new
            self.taken = n
            return new
        return []

    def listen(self, seconds):
        t, out = 0.0, []
        while t < seconds:
            self.sleep(0.05 * self.scale)
            t += 0.05
            out += self.poll()
        return out

    def command(self, byte, want, wait=0.6):
        """Send `byte`, collect replies until `want` bytes (after the line
        ACK) arrived or `wait` seconds passed; codes 16 and F0 from a ps2dev
        keyboard typing meanwhile are left out."""
        self.poll()
        self.chip.write(engine_base(0) + R_FIFO, tx_word(byte))
        got, t = [], 0.0
        while t < wait:
            self.sleep(0.01 * self.scale)
            t += 0.01
            got += self.poll()
            d = [decode(w)[0] for w in got]
            if d and d[0] in ("ACK", "NAK") and len([x for x in d[1:] if x not in (0x16, 0xF0)]) >= len(want):
                break
        d = [decode(w)[0] for w in got]
        replies = [x for x in d[1:] if x not in (0x16, 0xF0)] if d else []
        return {"sent": byte, "words": got, "line": d[0] if d else None, "replies": replies,
                "ok": bool(d) and d[0] == "ACK" and replies[:len(want)] == list(want)}


def check_typing(codes, text):
    makes, pending, bad = [], {}, 0
    i = 0
    while i < len(codes):
        c = codes[i]
        if c == 0xF0 and i + 1 < len(codes):
            k = codes[i + 1]
            if pending.get(k):
                pending[k] -= 1
            else:
                bad += 1
            i += 2
            continue
        makes.append(c)
        pending[c] = pending.get(c, 0) + 1
        i += 1
    unreleased = sum(pending.values())
    if text is None:
        ok = all(m == 0x16 for m in makes) and bad == 0
    else:
        ok = makes == [SET2[ch] for ch in text] and bad == 0
    return {"makes": makes, "stray_breaks": bad, "unreleased": unreleased, "ok": ok}


def run(link, out, argv=None, a=None, text=None, seconds=5.0, leds=0x02, out_dir=None, bitstream=None,
        div=DIV, wait=None, ask=None):
    ev = devbus.Evidence("ps2_peer", out, argv, out_dir, bitstream,
                         "Chronium PS/2 host with a PS/2 keyboard (peer named in the notes)",
                         "PS/2 keyboard or emulator: DATA JA3, CLK JA4, 4.7 kOhm pull-ups to 3.3 V")
    if a is not None:
        peer.record(ev, a, "ps2_stm32" if text is None else "ps2")
    chip = devbus.open_chip(link)
    ev.board(link, chip)
    p = Ps2(chip, link, div)
    res = {"text": text, "seconds": seconds}
    try:
        if text is not None:
            ev.log(f"Type '{text}' on the keyboard now ({seconds:g} s)" + (", then press Enter here" if wait else ""))
        else:
            ev.log(f"Listening {seconds:g} s: the ps2dev example types '1' (16, F0 16) once a second")
        words = p.listen(seconds)
        if wait:
            wait()
            words += p.poll()
        frames = [decode(w) for w in words]
        codes = [b for b, ok in frames if ok]
        res["frames"] = len(frames)
        res["frame_errors"] = sum(1 for b, ok in frames if ok is False)
        res["codes"] = codes
        typing = check_typing(codes, text)
        if text is None:
            typing["ok"] = typing["ok"] and len(typing["makes"]) >= max(1, int(seconds) - 1)
        res["typing"] = typing
        ev.log(f"received {len(frames)} frames, {res['frame_errors']} with a parity/framing error: "
               + " ".join(f"{c:02X}" for c in codes))
        ev.log(f"make codes {' '.join(f'{m:02X}' for m in typing['makes'])}; "
               f"{'as expected' if typing['ok'] else 'NOT as expected'}")
        steps = [("set LEDs 0xED", 0xED, [0xFA]), (f"LED byte {leds:#04x}", leds, [0xFA]),
                 ("reset 0xFF", 0xFF, [0xFA, 0xAA]), ("identify 0xF2", 0xF2, [0xFA, 0xAB, 0x83])]
        res["commands"] = []
        if not frames:
            ev.log("nothing received: commands skipped (check DATA/CLK, the pull-ups and the peer's power)")
            steps = []
            res["commands"] = [{"name": "none sent", "ok": False}]
        for name, byte, want in steps:
            c = p.command(byte, want, wait=1.5 if byte == 0xFF else 0.6)
            c["name"], c["want"] = name, want
            res["commands"].append(c)
            ev.log(f"  {name}: line {c['line']}, replies {' '.join(f'{x:02X}' if isinstance(x, int) else str(x) for x in c['replies'])}"
                   f" (want {' '.join(f'{x:02X}' for x in want)}): {'ok' if c['ok'] else 'FAIL'}")
        if ask:
            res["leds_seen"] = ask("Did the keyboard's LED change after the LED byte? [y/n] ")
    except devbus.BusError as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result=dict(res, go=False, error=str(e)))
        return 1
    res["commands_failed"] = sum(not c["ok"] for c in res["commands"])
    res["go"] = typing["ok"] and res["frame_errors"] == 0 and res["commands_failed"] == 0
    ev.log(("GO" if res["go"] else "NO-GO") + ": PS/2 scancodes, LED command, reset and identify")
    ev.limit("frames with a parity or framing error", 0, 0, "", "PS/2: odd parity, start 0, stop 1",
             ["result", "frame_errors"])
    ev.limit("commands without the expected replies", 0, 0, "",
             "PS/2 keyboard commands ED, FF, F2 (IBM PS/2 Technical Reference; Chapweske)",
             ["result", "commands_failed"])
    ev.limit("break codes without a make", 0, 0, "", "scan code set 2", ["result", "typing", "stray_breaks"])
    if a is not None:
        peer.attach_capture(ev, a)
    ev.save(result=res)
    return 0 if res["go"] else 1


def main(argv=None, link=None, out=None, wait=None, ask=None, div=DIV):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.ps2_peer", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--text", help="a word to type on a real keyboard (a-z, 0-9, space)")
    p.add_argument("--seconds", type=float, default=5.0, help="listening time (default 5)")
    p.add_argument("--leds", type=lambda s: int(s, 0), default=0x02, help="LED byte after 0xED")
    p.add_argument("--ask-leds", action="store_true", help="ask whether the keyboard's LED changed")
    peer.add_args(p, "ps2_stm32")
    a = p.parse_args(argv)
    if a.text is not None and a.peer_fw == peer.PEERS["ps2_stm32"]["fw"]:
        d = peer.PEERS["ps2"]
        a.peer_board, a.peer_fw, a.peer_fw_url, a.peer_fw_version = d["board"], d["fw"], d["url"], d["version"]
    if a.ask_leds and ask is None:
        ask = input
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a,
               a.text.lower() if a.text else None, a.seconds, a.leds, a.out, a.bit, div, wait, ask)


if __name__ == "__main__":
    sys.exit(main())
