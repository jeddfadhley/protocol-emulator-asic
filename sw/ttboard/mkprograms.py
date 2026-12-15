#!/usr/bin/env python3
"""Turn assembled Chronium programs into chronium_programs.py, the data file
that chronium.py loads on the Tiny Tapeout demo board.

MicroPython cannot run the assembler, so the PC assembles each program and
writes the whole load sequence as SPI bursts: (address, data bytes) pairs,
one SPI transaction each. A burst covers consecutive registers, or repeated
writes to a streaming port (RAM_DATA, an engine FIFO).

    python3 sw/ttboard/mkprograms.py                  # the demo set -> sw/ttboard/chronium_programs.py
    python3 sw/ttboard/mkprograms.py --only HELLO VGA
    # your own program: engine 0 runs my.pasm (EngineConfig fields as k=v)
    python3 sw/ttboard/mkprograms.py --custom MINE \\
        --engine 0 my.pasm clkdiv=53,out_base=12,set_base=12,set_count=1,out_right=1,x=7 \\
        --pin-set 0x1000 -o chronium_programs.py

Every program in the file starts the same way: the reset prelude
(pemu.host.reset_writes: engines, MAC and all three DMA channels stopped,
FIFOs flushed, FLAGS cleared, PIN_OE 0, PIN_OUT at the program's idle
levels, BANK 0), so a program loaded over another one inherits nothing; then
the register writes (any PIN_OE among them comes after the idle levels are
set); then the start (pemu.host.start_writes): one CTRL write that enables
engines 0/1 and restarts every engine in the mask on the same clock, and,
when engine 2 is used, a CTRL2 write that enables it on the next write.
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "board"))

from pemu.asm import assemble_file  # noqa: E402
from pemu.host import EngineConfig, config_writes, load_writes, reset_writes, start_writes  # noqa: E402
from pemu.model import A_BANK, A_PIN_OE, is_port  # noqa: E402

CLK_HZ = 50_000_000

# The demo set: names in this file -> gen_demos.py demo names.
DEFAULT = {
    "HELLO": "UART_TX",        # 115200 8N1 on uo_out[4], the demo board's UART RX
    "LOOPBACK": "UART_LOOPBACK",
    "VGA": "VGA",              # TinyVGA Pmod on the uio header
    "MUSIC": "MUSIC",          # speaker or TT Audio Pmod on uio[7]
}


def sequence(writes, enable, loopback=False, pin_set=0):
    """The full load sequence as (address, value) register writes: the reset
    prelude with the idle levels `pin_set` (before any PIN_OE in `writes`),
    the writes, the start."""
    return reset_writes(pin_set) + list(writes) + start_writes(enable, loopback)


def bursts(writes):
    """Group register writes into SPI transactions. A transaction writes
    each word to its address, then moves to the next address unless the
    address is a streaming port (isa.md section 4), so consecutive
    addresses, or repeats of a port, share one transaction. BANK changes
    which addresses are ports, so a write to BANK ends a group."""
    out, bank = [], 0
    cur_addr, nxt, data = None, None, bytearray()
    for addr, value in writes:
        if cur_addr is not None and addr == nxt:
            data += bytes(((value >> 8) & 0xFF, value & 0xFF))
        else:
            if cur_addr is not None:
                out.append((cur_addr, bytes(data)))
            cur_addr, data = addr, bytearray(((value >> 8) & 0xFF, value & 0xFF))
        if addr == A_BANK:
            out.append((cur_addr, bytes(data)))
            cur_addr, nxt, data = None, None, bytearray()
            bank = value
            continue
        nxt = addr if is_port(addr, bank) else (addr + 1) & 0x7F
    if cur_addr is not None:
        out.append((cur_addr, bytes(data)))
    return out


def ctrl_readback(enable, loopback):
    """What (CTRL, CTRL2) read after the start: CTRL [2] loopback, [1:0]
    enables of engines 0/1; CTRL2 [0] engine 2's enable. A chip that lost
    its state reads (0, 0), so an engine-2-only program is still checked."""
    return ((enable & 3) | (4 if loopback else 0), (enable >> 2) & 1)


def from_demos(only=None):
    import gen_demos
    demos = {name: d for name, d in gen_demos.demos()}
    for ours, theirs in DEFAULT.items():
        if only and ours not in only:
            continue
        desc, writes, enable, loopback, pin_set = demos[theirs]
        yield ours, desc, ctrl_readback(enable, loopback), sequence(writes, enable, loopback, pin_set)


def parse_cfg(text):
    kw = {}
    for item in filter(None, (text or "").split(",")):
        k, v = item.split("=")
        kw[k.strip()] = int(v, 0)
    return EngineConfig(**kw)


def custom(name, engines, pin_set=0, pin_oe=0, loopback=False):
    writes, enable = [], 0
    if pin_oe:
        writes.append((A_PIN_OE, pin_oe))
    for engine, path, cfg in engines:
        e = int(engine)
        prog = assemble_file(path)
        cfg = parse_cfg(cfg)
        writes += load_writes(e, prog, 0) + config_writes(e, prog, 0, cfg)
        enable |= 1 << e
    desc = "custom: " + ", ".join("engine %s runs %s" % (e, os.path.basename(p)) for e, p, _ in engines)
    return name, desc, ctrl_readback(enable, loopback), sequence(writes, enable, loopback, pin_set)


def render(programs):
    out = ['"""Chronium programs for chronium.py. Generated by mkprograms.py - do not edit."""', "",
           "CLK_HZ = %d" % CLK_HZ, "",
           "# name: (description, (CTRL, CTRL2) read-back once started, SPI write bursts)",
           "# A burst is (register address, big-endian 16-bit words).",
           "PROGRAMS = {"]
    for name, desc, check, writes in programs:
        out.append("    %r: (" % name)
        out.append("        %r," % desc)
        out.append("        (%#x, %#x)," % check)
        out.append("        (")
        for addr, data in bursts(writes):
            out.append("            (%#04x, %r)," % (addr, data))
        out.append("        )),")
    out.append("}")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--output", default=os.path.join(HERE, "chronium_programs.py"))
    ap.add_argument("--only", nargs="+", help="demo programs to include (%s)" % ", ".join(DEFAULT))
    ap.add_argument("--custom", metavar="NAME", help="add your own program under this name")
    ap.add_argument("--engine", nargs=3, action="append", default=[],
                    metavar=("N", "FILE.pasm", "CFG"), help="engine N runs FILE with EngineConfig k=v,...")
    ap.add_argument("--pin-set", type=lambda s: int(s, 0), default=0,
                    help="idle output levels (PIN_OUT), set before PIN_OE and the start")
    ap.add_argument("--pin-oe", type=lambda s: int(s, 0), default=0, help="PIN_OE value (uio drivers)")
    ap.add_argument("--loopback", action="store_true")
    ap.add_argument("--no-demos", action="store_true", help="only the --custom program")
    args = ap.parse_args(argv)
    programs = [] if args.no_demos else list(from_demos(args.only))
    if args.custom:
        if not args.engine:
            ap.error("--custom needs at least one --engine")
        programs.append(custom(args.custom, args.engine, args.pin_set, args.pin_oe, args.loopback))
    text = render(programs)
    if args.output == "-":
        sys.stdout.write(text)
    else:
        with open(args.output, "w") as f:
            f.write(text)
    return text


if __name__ == "__main__":
    main()
