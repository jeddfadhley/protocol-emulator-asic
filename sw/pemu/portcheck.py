"""Does closing the serial port stop Chronium?  `python3 -m pemu.portcheck`

The lab bug of 10 Dec 2026: a tone started by a command stopped when the
command exited, and CTRL read 0 afterwards. Two causes fit that; this check
tells them apart on the board in one go (Basys 3 plugged in, Chronium
bitstream loaded, no wiring, engines stay stopped: only the event flags and
the packet RAM are written).

Each step runs in its own Python process, so the port really is closed and
opened again in between:

  1 closed  reset, set flag 0, close() (waits for every reply), exit.
            Flag 0 gone afterwards = closing/opening the port resets the
            board (FTDI line, RTL): not fixable in the host software.
  2 raw     2 KB of posted RAM writes, then flag 1, then the port is closed
            the way pyserial alone does it (no waiting). On macOS flag 1 is
            expected to be lost: that is the bug's mechanism, shown.
  3 exit    the same writes, then flag 2, and the program just ends without
            close(): SerialLink's exit hook must deliver flag 2.

PASS = flags 0 and 2 set (and the RAM written). Exit status 0 on PASS.
"""

import argparse
import atexit
import os
import subprocess
import sys

FLAG_CLOSED, FLAG_RAW, FLAG_EXIT = 1, 2, 4
BURST = 4            # RAM fills of 128 words before the flag write (about 2 KB)


def _pattern(i):
    return (0x5A00 + i * 37) & 0xFFFF


def child(mode, port):
    from . import fpga
    link = fpga.SerialLink(port)
    chip = fpga.pemu_board.Pemu(link)
    pb = fpga.pemu_board
    if mode == "closed":
        link.reset()                                  # engines off, flags 0
        chip.write(pb.A_FLAG_SET, FLAG_CLOSED)
        link.close()
        return
    for _ in range(BURST):
        chip.ram_write(0, [_pattern(i) for i in range(128)])
    chip.write(pb.A_FLAG_SET, FLAG_RAW if mode == "raw" else FLAG_EXIT)
    if mode == "raw":                                 # the old behaviour
        link._closed = True
        atexit.unregister(link._close_at_exit)
        link.ser.close()
    # mode "exit": no close() at all; the exit hook must deliver the writes


def verdict(after_closed, after_raw, after_exit, ram_ok):
    """(passed, lines) from the FLAGS value read after each step."""
    lines = []
    reset = not after_closed & FLAG_CLOSED
    lines.append("1 closed: " + ("FLAG 0 GONE: the board is reset when the port closes or "
                                 "opens (hardware/RTL cause, see the draft)" if reset else
                                 "flag 0 kept: closing and opening the port does not reset Chronium"))
    lost = not after_raw & FLAG_RAW
    lines.append("2 raw:    " + ("flag 1 lost: closing the port drops queued writes (the bug's "
                                 "mechanism)" if lost else
                                 "flag 1 arrived (queue was empty in time; not a failure)"))
    ok_exit = bool(after_exit & FLAG_EXIT)
    lines.append("3 exit:   " + ("flag 2 arrived: the exit hook delivers posted writes" if ok_exit
                                 else "FLAG 2 LOST: the exit hook did not deliver the writes"))
    lines.append("RAM:      " + ("128 words as written" if ram_ok else "DIFFERS from what was written"))
    passed = not reset and ok_exit and ram_ok
    lines.append("PASS" if passed else "FAIL")
    return passed, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", default=os.environ.get("PEMU_PORT"))
    ap.add_argument("--child", choices=["closed", "raw", "exit"], help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.child:
        child(a.child, a.port)
        return 0
    from . import fpga
    sw = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    port = a.port or fpga.find_port()
    print(f"port {port}")

    def step(mode):
        subprocess.run([sys.executable, "-m", "pemu.portcheck", "--child", mode, "--port", port],
                       cwd=sw, check=True)
        with fpga.SerialLink(port) as link:          # opening must not reset either
            chip = fpga.pemu_board.Pemu(link)
            flags = chip.read(fpga.pemu_board.A_FLAGS) & 0xFF
            ram = chip.ram_read(0, 128) if mode == "exit" else None
        print(f"  after {mode}: FLAGS = {flags:#04x}")
        return flags, ram

    f1, _ = step("closed")
    f2, _ = step("raw")
    f3, ram = step("exit")
    passed, lines = verdict(f1, f2, f3, ram == [_pattern(i) for i in range(128)])
    with fpga.SerialLink(port) as link:              # leave the flags clear
        fpga.pemu_board.Pemu(link).write(fpga.pemu_board.A_FLAG_CLR, 0xFF)
    print("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
