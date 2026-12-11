"""Chronium as a PS/2 host against a USB keyboard, through the Basys 3's own
USB HID host (a PIC24 running Digilent's firmware, which presents the
keyboard as a PS/2 device on the FPGA pins PS2Clk C17 and PS2Data B17).

    cd sw
    python3 -m pemu.ps2_bridge --bit pemu_basys3_ps2.bit          # loads it, then asks you to type

This needs the PS/2 bridge VARIANT bitstream (fpga/basys3/pemu_basys3_ps2.v,
`make PROJECT=pemu_basys3_ps2 XDC=basys3_ps2.xdc`), NOT the lock bitstream:
it puts Chronium pin 2 (DATA) on PS2Data and pin 3 (CLK) on PS2Clk, open
drain; JA3/JA4 become monitors of the two lines. The chip is unchanged.
Wiring: none. Plug a USB keyboard (not a hub, not a keyboard+mouse combo:
the PIC24 firmware has no hub support) into the Basys 3's USB-A port.

Chronium runs sw/programs/ps2_host.pasm (unchanged; 1 us ticks, CLKDIV 49),
set up exactly as pemu.ps2_peer does.

Steps (host-to-keyboard commands from the Basys 3 Reference Manual, section
6.2 Keyboard, Table 3: ED, EE, F3, FE, FF):
  1. type --text (default "chronium") within --seconds, then press Enter:
     the make codes (scan code set 2) must spell it, each released;
  2. 0xED + 0x04 (Caps Lock on): line ACK and 0xFA after each byte; you
     say whether the keyboard's Caps Lock LED lit (y/n, recorded);
     0xED + 0x00 turns it off again (0xFA each);
  3. 0xEE (echo): line ACK, then 0xEE;
  4. 0xFF (reset): line ACK, 0xFA, then 0xAA (self-test passed).

Exit status 0 = GO (all of it, no parity or framing error, the LED seen,
and the loaded bitstream is the variant), 1 = NO-GO.
"""

import argparse
import os
import subprocess
import sys

from . import devbus
from .ps2_peer import DIV, Ps2, check_typing, decode

VARIANT = "basys-ps2-bridge variant (NOT the lock bitstream)"
# SHA-256 of pemu_basys3_ps2.bit built from commit 53a18371 (branch
# basys-ps2-bridge) with the openXC7 flow of fpga/basys3/Makefile
# (regymm/openxc7 container; 63.35 MHz estimate, PASS at 50 MHz).
VARIANT_SHA256 = "431393a4105ee15507a35f57a1baa95f9ab8856981b759f666566bde92975e46"
PEER = "Digilent Basys 3 PIC24 USB-HID bridge, factory firmware"
CAPS = 0x04                       # LED byte: bit 0 Scroll, bit 1 Num, bit 2 Caps Lock
SOURCE = "Basys 3 Reference Manual 6.2 Keyboard, Table 3; IBM PS/2 keyboard protocol"


def load_bitstream(path, out, run=subprocess.run):
    """Program the Basys 3 (SRAM, not flash) with openFPGALoader."""
    cmd = ["openFPGALoader", "-b", "basys3", path]
    print("loading: " + " ".join(cmd), file=out, flush=True)
    r = run(cmd, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or "") + (r.stderr or "")


def run(link, out, argv=None, text="chronium", seconds=15.0, out_dir=None, bitstream=None,
        keyboard=None, div=DIV, wait=None, ask=None, load_log=None, notes=()):
    ev = devbus.Evidence("ps2_bridge", out, argv, out_dir, bitstream,
                         "Chronium PS/2 host with a USB keyboard through the Basys 3's PS/2 bridge "
                         "(Digilent PIC24 firmware)",
                         "none: the Basys 3's own USB HID host (PS2Clk C17, PS2Data B17); "
                         "JA3/JA4 monitor the lines")
    sha = (ev.data["bitstream"] or {}).get("sha256")
    is_variant = None if VARIANT_SHA256 is None or sha is None else sha == VARIANT_SHA256
    ev.data["bitstream_variant"] = VARIANT
    if ev.data["bitstream"]:
        ev.data["bitstream"]["variant"] = VARIANT
        ev.data["bitstream"]["is_known_variant_build"] = is_variant
    ev.data["peer"] = {"board": PEER, "firmware": "Digilent PIC24 USB HID host firmware, as shipped",
                       "modified": False, "written_by_us": False, "keyboard": keyboard or "not given"}
    if load_log is not None:
        ev.texts.append(("logs/openfpgaloader.txt", load_log))
    ev.notes.append(f"Bitstream: {VARIANT}. Chronium pins 2 and 3 are wired by the FPGA wrapper to the "
                    "Basys 3's PS2Data (B17) and PS2Clk (C17); the chip RTL is the frozen one.")
    ev.notes.append(f"Peer: {PEER}. Keyboard: {keyboard or 'not given'} (a USB keyboard; the PIC24 "
                    "converts it to PS/2, so this is not a PS/2 keyboard).")
    ev.notes.extend(notes)
    ev.log(f"bitstream: {VARIANT}" + (f", SHA-256 {sha}" if sha else ", SHA-256 not given (--bit)"))
    if is_variant is False:
        ev.log(f"warning: this .bit is not the recorded variant build ({VARIANT_SHA256})")
    ev.log(f"peer: {PEER}; keyboard: {keyboard or 'not given'}")
    chip = devbus.open_chip(link)
    ev.board(link, chip)
    p = Ps2(chip, link, div)
    res = {"text": text, "seconds": seconds, "keyboard": keyboard}
    try:
        ev.log(f"Type '{text}' on the USB keyboard now ({seconds:g} s)" + (", then press Enter here" if wait else ""))
        words = p.listen(seconds)
        if wait:
            wait()
            words += p.poll()
        frames = [decode(w) for w in words]
        codes = [b for b, ok in frames if ok]
        res["words"] = words
        res["frames"] = len(frames)
        res["frame_errors"] = sum(1 for b, ok in frames if ok is False)
        res["codes"] = codes
        typing = check_typing(codes, text)
        res["typing"] = typing
        ev.log(f"received {len(frames)} frames, {res['frame_errors']} with a parity/framing error: "
               + " ".join(f"{c:02X}" for c in codes))
        ev.log(f"make codes {' '.join(f'{m:02X}' for m in typing['makes'])}; "
               f"{'as expected' if typing['ok'] else 'NOT as expected'}")
        res["commands"] = []
        res["leds_seen"] = None

        def cmd(name, byte, want, wait_s=0.6):
            c = p.command(byte, want, wait=wait_s)
            c["name"], c["want"] = name, want
            res["commands"].append(c)
            ev.log(f"  {name}: line {c['line']}, replies "
                   f"{' '.join(f'{x:02X}' if isinstance(x, int) else str(x) for x in c['replies'])}"
                   f" (want {' '.join(f'{x:02X}' for x in want)}): {'ok' if c['ok'] else 'FAIL'}")
            return c

        if not frames:
            ev.log("nothing received: commands skipped (is the variant bitstream loaded and the "
                   "keyboard in the USB-A port?)")
            res["commands"] = [{"name": "none sent", "ok": False}]
        else:
            cmd("set LEDs 0xED", 0xED, [0xFA])
            cmd(f"LED byte {CAPS:#04x} (Caps Lock on)", CAPS, [0xFA])
            if ask:
                ans = ask("Is the keyboard's Caps Lock LED on now? [y/n] ").strip().lower()
                res["leds_seen"] = "y" if ans.startswith("y") else "n"
                ev.log(f"owner: Caps Lock LED {'on' if res['leds_seen'] == 'y' else 'NOT on'}")
            cmd("set LEDs 0xED", 0xED, [0xFA])
            cmd("LED byte 0x00 (all off)", 0x00, [0xFA])
            cmd("echo 0xEE", 0xEE, [0xEE])
            cmd("reset 0xFF", 0xFF, [0xFA, 0xAA], 1.5)
    except devbus.BusError as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result=dict(res, go=False, error=str(e)))
        return 1
    res["commands_failed"] = sum(not c["ok"] for c in res["commands"])
    res["led_confirmed"] = res["leds_seen"] == "y"
    res["go"] = (typing["ok"] and res["frame_errors"] == 0 and res["commands_failed"] == 0
                 and res["led_confirmed"] and is_variant is not False)
    ev.log(("GO" if res["go"] else "NO-GO") + ": scan codes, Caps Lock LED, echo and reset "
           "through the Basys 3's PS/2 bridge")
    if res["leds_seen"] != "y":
        ev.log("  the LED was not confirmed: the claim needs the owner's 'y'")
    ev.limit("frames with a parity or framing error", 0, 0, "", "PS/2: odd parity, start 0, stop 1",
             ["result", "frame_errors"])
    ev.limit("commands without the expected replies", 0, 0, "", SOURCE, ["result", "commands_failed"])
    ev.limit("break codes without a make", 0, 0, "", "scan code set 2", ["result", "typing", "stray_breaks"])
    ev.save(result=res)
    return 0 if res["go"] else 1


def main(argv=None, link=None, out=None, wait=None, ask=None, div=DIV, loader=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.ps2_bridge", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--no-load", action="store_true",
                   help="do not program --bit with openFPGALoader (it is already loaded)")
    p.add_argument("--text", default="chronium", help="the word to type (a-z, 0-9, space; default chronium)")
    p.add_argument("--seconds", type=float, default=15.0, help="typing time before Enter (default 15)")
    p.add_argument("--keyboard", help="the USB keyboard's make and model (asked if not given)")
    p.add_argument("--note", action="append", default=[], help="a line for the witness's notes; repeat")
    a = p.parse_args(argv)
    if ask is None:
        ask = input
    if wait is None:
        def wait():
            input()
    keyboard = a.keyboard or ask("USB keyboard make and model (as printed on it): ").strip() or None
    load_log = None
    if a.bit and not a.no_load:
        if not os.path.exists(a.bit):
            print(f"NO-GO: {a.bit} not found", file=out)
            return 1
        ok, load_log = (loader or load_bitstream)(a.bit, out)
        if not ok:
            print("NO-GO: openFPGALoader failed:\n" + load_log, file=out)
            return 1
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a.text.lower(), a.seconds, a.out,
               a.bit, keyboard, div, wait, ask, load_log, a.note)


if __name__ == "__main__":
    sys.exit(main())
