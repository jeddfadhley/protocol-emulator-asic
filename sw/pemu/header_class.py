"""EXPLORATORY (branch proof-class, December 2026). Nothing here is a counted result.

A second, weaker class for the timing tool: programs whose pin-write ticks
depend on a header word, but on nothing else the host sends. `python3 -m
pemu.timing prog.pasm --same SPEC` holds the header equal in the two copies
and checks that the rest of the data cannot move a pin write. SPEC names the
instruction that takes the word (its program word index), because that fixes
where the word sits in a message.

    python3 -m pemu.header_class            # the verdict on the eight candidates

Every claim is for one exact sequence of header words: the tool says nothing
about two runs whose headers differ, and their edges do differ.
"""
import os

from .timing import analyse, load_shipped, parse_header, shipped_cfgs

PROGRAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "programs")

# name: (SPEC, what is held equal and why it is the header, what stays free)
CANDIDATES = {
    "jtag": ("0", "Word 0 of each command: the number of TCK cycles minus 1. It is the firmware's own count "
             "word and never reaches a pin.", "every TMS and TDI bit of the scan, and TDO"),
    "swd": ("0:7", "The first 7 bits out of each command word: the bit count minus 1, and read or write. They "
            "are the firmware's own command and never reach a pin.",
            "every SWDIO bit written (request, data, parity) and read. A read command has no free TX bits"),
    "eth_tx": ("1", "Word 0 of each frame: the number of bits minus 1. It never reaches a pin.",
               "every bit on the wire: preamble, addresses, type, payload, FCS"),
    "eth_tx_fcs": ("8", "Word 2 of each frame: the number of bits minus 1. It never reaches a pin.",
                   "the CRC preset (words 0 and 1) and every bit on the wire"),
    "onewire": ("0:1", "Bit 0 of each word: send a reset first. It is a firmware flag, not a bus bit.",
                "the byte sent, and every bit read back"),
    "qspi_read": ("0=31,4,5", "The three counts: command and address clocks (fixed at 32), dummy clocks, quad "
                  "clocks. None reaches a pin. The first must be a fixed multiple of 16: with another count the "
                  "firmware takes the next count from leftover address bits, so the address moves edges.",
                  "the command and 24-bit address, and every bit read"),
    "mdio": ("0", "Word 0 of each frame: start, opcode, PHY address, register address, turnaround. This is the "
             "header of IEEE 802.3 clause 22, but it IS sent on the wire, and the program reads only its top "
             "bits (read or write).", "the 16 data bits of a write, or the bits a read returns"),
    # rejected: holding enough equal means holding every host word equal
    "usb_ls_tx": ("0,3", "Every 2-bit line state, because the end marker can be any of them. That is the whole "
                  "packet, so the claim is empty.", "nothing"),
}


def check(name, spec=None):
    """The tool's result for a candidate, in its shipped configuration."""
    prog = load_shipped(os.path.join(PROGRAMS, name + ".pasm"))
    cfg = parse_header(prog, shipped_cfgs(name)[0], spec or CANDIDATES[name][0])
    return prog, cfg, analyse(prog, cfg)


def main():
    print("EXPLORATORY, not a counted result. Held equal per program, and the tool's verdict:")
    for name, (spec, held, free) in CANDIDATES.items():
        _, _, r = check(name)
        print(f"{name:11} --same {spec:9} {'REJECTED' if r.flagged else 'not flagged'}"
              f"{'' if r.data_decisions else ', no decision reads data'}\n    same: {held}\n    free: {free}")


if __name__ == "__main__":
    main()
