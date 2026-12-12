"""Generates pd_rx.pasm (the USB PD BMC receiver firmware for engine 0).

    python3 stranger/usb_power_delivery/gen.py [K]

The generated pd_rx.pasm is what handin.py loads; this script is only the
author's tool (the firmware has many near-identical bit-reading blocks
whose delays are counted here).

Engine 0, CLKDIV 0 (1 tick = 1 clock = 20 ns), IN_BASE = JMP_PIN = 8
(ui_in[0] = CC). Registers:
  X     5-bit symbol shift (X = 2X + bit), then the decoded nibble
  Y     constant 1 (the "+ bit" of X = 2X + bit)
  ISR   nibble packer: IN_RIGHT, autopush at 16 -> RX FIFO -> RX DMA -> RAM
  OSR   bit counter of a symbol (PULL_THRESH 5, autopull off)
  flag0 the CC level at the previous bit's sample point
Bit recovery (BMC): every bit starts with a transition. The program waits
for that edge (`wait any edge`), counts K clocks (about 0.7 UI) and samples
CC. Between two sample points there are 2 transitions for a 1 (boundary +
mid-bit) and 1 for a 0, so bit = (level now == level at last sample).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
K = int(sys.argv[1]) if len(sys.argv) > 1 else 115   # edge -> sample, in clocks
WAIT = "wait any edge 0 timeout"

_n = [0]


def lab(p):
    _n[0] += 1
    return f"{p}{_n[0]}"


def pad_after(wait_line, pre):
    """The wait line (with delay) + pre instructions + nops so that the
    sample `jmp pin` runs exactly K ticks after the wait completes."""
    left = K - 1 - len(pre)
    d = min(left, 31)
    out = [f"{wait_line} [{d}]"] if d else [wait_line]
    left -= d
    out += pre
    while left > 0:
        n = min(left, 32)
        out.append(f"nop [{n - 1}]" if n > 1 else "nop")
        left -= n
    return out


def bitblock(kind, label=None, wait=WAIT, pre=()):
    """One bit: wait for its leading edge, sample at K.
    kind 'acc': X = 2X + bit (the doubling is in pre); 'dec': X = bit
    (set x, 0 in pre); 'flag': only track the level (X untouched)."""
    lines = []
    body = pad_after(wait, list(pre))
    if label:
        body[0] = f"{label}: {body[0]}"
    lines += body
    s1, d = lab("s1_"), lab("d_")
    add = {"acc": "mov x, x + y", "dec": "set x, 1"}.get(kind)
    lines.append(f"jmp pin, {s1}")
    if add:
        lines += ["skip flag 0", add, "clr flag, 0", f"jmp {d}",
                  f"{s1}: skip !flag 0", add, "set flag, 0"]
    else:
        lines += ["clr flag, 0", f"jmp {d}", f"{s1}: set flag, 0"]
    lines.append(f"{d}:")
    return lines


def skiploop(n, after):
    """Read n bits (n >= 1) only for their levels, then `after` lines."""
    L = lab("skip")
    return [f"set x, {n - 1}"] + bitblock("flag", L) + [f"jmp x--, {L}"] + after


# ---------------------------------------------------------------- page 0
# idle, the symbol loop, the nibble handlers
SOP_IDS = {"SOP": 1, "SOP'": 2, "SOP''": 3, "SOP'_Debug": 4, "SOP''_Debug": 5,
           "Hard_Reset": 6, "Cable_Reset": 7}
MARK = 0x10              # SOP word = MARK | id

page0 = [
    "idle: wait any edge 0 timeout     ; until TIMEOUT clocks pass with no edge -> trap -> hunt",
    "jmp idle",
    "sym: mov osr, null                ; a symbol: 5 bits, counted by the OSR count",
]
page0 += bitblock("acc", "sbit", pre=["mov x, x + x"])
page0 += ["out null, 1", "jmp !osre, sbit",
          "mov x, x + x                    ; 2 * symbol (low 6 bits), symbol bit 4 = first bit",
          "page 1", "mov pc, x                       ; table in page 1"]
for nib in range(16):
    page0 += [f"nib{nib}: set x, {nib}", "jmp nibin"]
page0 += ["nibin: in x, 4                ; IN_RIGHT: first nibble ends at bits 3..0; autopush at 16",
          "jmp sym"]

# ---------------------------------------------------------------- page 1
# the 4b5b table: entry 2*s for s = bits in arrival order (first bit = bit 4)
CODES = {0x1E: 0, 0x09: 1, 0x14: 2, 0x15: 3, 0x0A: 4, 0x0B: 5, 0x0E: 6, 0x0F: 7,
         0x12: 8, 0x13: 9, 0x16: 10, 0x17: 11, 0x1A: 12, 0x1B: 13, 0x1C: 14, 0x1D: 15}


def rev5(v):
    return int(f"{v:05b}"[::-1], 2)


table = []
for s in range(32):
    code = rev5(s)               # the code as written bit4..bit0 (bit 0 sent first)
    if code in CODES:
        table.append(f"ljmp nib{CODES[code]}")
    else:                        # EOP ends the packet; a K-code or bad code aborts it
        table.append("ljmp idle")

# ---------------------------------------------------------------- pages 2+
# hunt: find the preamble's end and the ordered set
chunks = []
hunt = ["hunt: clr flag, 0                ; trap target: the line has been quiet",
        "mov isr, null", "set y, 1"]
hunt += bitblock("dec", None, wait="wait 1 pin 0", pre=["set x, 0"])   # first preamble edge
hunt += ["jmp !x, hA", "ljmp gotR1"]
hunt += bitblock("dec", "hA", pre=["set x, 0"]) + ["jmp !x, hS1"]     # last bit was 0
hunt += bitblock("dec", "hB", pre=["set x, 0"]) + ["jmp !x, hA", "ljmp gotR1"]
hunt += ["hS1: ljmp gotS1"]
chunks.append(hunt)


def leaf(name, n_skip, then):
    return [f"set x, {MARK | SOP_IDS[name]}", "in x, 16              ; push the SOP word",
            f"set x, {n_skip - 1}", f"ljmp {then}"]


# R1 seen with 1 bit of it read: 4 more bits, then K2 = R1 (Hard) or S1 (Cable)
r1 = ["gotR1: nop"] + skiploop(4, []) + bitblock("dec", None, pre=["set x, 0"])
r1 += ["jmp !x, cable"] + leaf("Hard_Reset", 14, "skipidle")
r1 += ["cable:"] + leaf("Cable_Reset", 14, "skipidle")
chunks.append(r1)

# S1 seen with 2 bits read: 3 more, then K2 in {S1, S3, R2}
s1 = ["gotS1: nop"] + skiploop(3, []) + bitblock("dec", None, pre=["set x, 0"])
s1 += ["jmp !x, k2b0is0", "ljmp k2R2"]
s1 += ["k2b0is0:"] + bitblock("dec", None, pre=["set x, 0"])
s1 += ["ljmp !x, k2S1"] + leaf("SOP''", 13, "skipsym")
chunks.append(s1)
s1 = ["k2S1: nop"] + skiploop(4, []) + bitblock("dec", None, pre=["set x, 0"])
s1 += ["jmp !x, isSOP"] + leaf("SOP'", 8, "skipsym")
s1 += ["isSOP:"] + leaf("SOP", 8, "skipsym")
chunks.append(s1)

r2 = ["k2R2: nop"] + skiploop(4, []) + bitblock("dec", None, pre=["set x, 0"])
r2 += ["jmp !x, dbg2"] + leaf("SOP'_Debug", 9, "skipsym")
r2 += ["dbg2:"] + leaf("SOP''_Debug", 9, "skipsym")
chunks.append(r2)

L1 = lab("skip")
chunks.append(["skipsym: nop"] + bitblock("flag", L1) + [f"jmp x--, {L1}", "ljmp sym"])
L2 = lab("skip")
chunks.append(["skipidle: nop"] + bitblock("flag", L2) + [f"jmp x--, {L2}", "ljmp idle"])


def words(lines):
    n = 0
    for ln in lines:
        t = ln.split(";")[0].strip()
        if ":" in t:
            t = t.split(":", 1)[1].strip()
        if t:
            n += 2 if t.startswith("ljmp") else 1
    return n


FILL = "jmp 0"   # never reached


def place(out, page_lines, pageno):
    n = words(page_lines)
    assert n <= 64, (pageno, n)
    out += [f"; ---- page {pageno} ({n} words)"] + page_lines + [FILL] * (64 - n)


out = [".program pd_rx", ".trap hunt"]
place(out, page0, 0)
place(out, table, 1)
pageno, cur = 2, []
for c in chunks:
    if words(cur) + words(c) > 64:
        place(out, cur, pageno)
        pageno, cur = pageno + 1, []
    cur = cur + c
out += [f"; ---- page {pageno} ({words(cur)} words)"] + cur + ["jmp 0"]

src = "\n".join(out) + "\n"
hdr = ("; USB Power Delivery (BMC) receiver for Chronium engine 0. GENERATED by gen.py\n"
       f"; (K = {K} clocks from a bit's leading edge to its sample point); see gen.py's docstring.\n")
with open(os.path.join(HERE, "pd_rx.pasm"), "w") as f:
    f.write(hdr + src)
print("pages", pageno + 1, "last page words", words(cur))
