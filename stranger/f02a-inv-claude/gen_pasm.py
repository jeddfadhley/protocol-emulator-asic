"""Generates hexpair_rx.pasm (the firmware). Run: python3 gen_pasm.py
The .pasm is the hand-in; this script only lays the jump tables out at fixed
page addresses (the assembler has no .org). See NOTES.md for the design.

Timing: T = the tick a pin wait completes on a rising edge. Every path from
T reaches tail31 at T+31 and the segmented wait (segwait) at T+49
(END: T+99). Comments "Tn" give the tick of each instruction.
"""
import os

pages = {p: [] for p in range(8)}   # page -> list of (label or None, text)


def put(page, text, label=None):
    pages[page].append((label, text))


def nwords(lines):
    return sum(2 if t.startswith("ljmp") else 1 for _, t in lines)


def at(page, word):                  # pad a page up to a word index
    while nwords(pages[page]) < word:
        put(page, "nop")
    assert nwords(pages[page]) == word, (page, word, nwords(pages[page]))


# ---------------- page 0: entry, segmented wait, LEAD, contexts, errors
P = 0
put(P, "jmp pin, err_start", "boot")          # error 1: first sample high
put(P, "jmp idle")
put(P, "wait 1 pin 0 timeout", "segwait")     # 99 evaluations (TIMEOUT 98)
put(P, "mov pc, osr")                         # edge: go to the context handler
put(P, "jmp x--, segwait", "trap")            # trap: 1 tick -> 100-tick segments
put(P, "wake flag 0")                         # X ran out: in a message -> error
put(P, "wait 1 pin 0", "idle")                # T   (LEAD, or wake while open)
put(P, "skip !flag 0")                        # T+1
put(P, "jmp err_pos")                         # T+2 (interval too long in a message)
put(P, "set flag, 0")                         # T+3 message open
put(P, "set x, 31")                           # T+4
put(P, "mov crc, ::x")                        # T+5 V = 0xF800 (CRC-5 start 31)
put(P, "mov crc, crc swap")                   # T+6
put(P, "set x, 26")                           # T+7
put(P, "mov crc, x")                          # T+8
put(P, "mov crc, crc swap")                   # T+9 H = 26 symbols allowed
put(P, "mov isr, null")                       # T+10 no symbol held
put(P, "set y, CTX_FIRST")                    # T+11
put(P, "mov osr, y")                          # T+12
put(P, "set x, 10 [16]")                      # T+13..29  LEAD a=0: X0 = (5-0)+5
put(P, "jmp tail31")                          # T+30
# context handlers (addresses <= 31, OSR holds one); entered at T+2
put(P, "set y, CTX_SECOND", "ctx_first")      # T+2
put(P, "mov osr, y")                          # T+3
put(P, "page 1")                              # T+4
put(P, "mov pc, x")                           # T+5 -> table 1 at T+6
put(P, "page 2", "ctx_second")                # T+2
put(P, "mov pc, x")                           # T+3 -> table 2 at T+4
put(P, "page 3", "ctx_second5")               # T+2
put(P, "mov pc, x")                           # T+3 -> table 3 at T+4
put(P, "jmp err_gap", "ctx_gap")              # rise < 3000 after END
put(P, "skip pin", "tail31")                  # T+31 width >= 32 (see NOTES)
put(P, "jmp err_width")                       # T+32
put(P, "nop [13]")                            # T+33..46
put(P, "jmp pin, err_width")                  # T+47 width <= 47
put(P, "jmp segwait")                         # T+48 -> segwait at T+49
# errors: push ~code, then stop
for code, name in [(1, "err_start"), (3, "err_width"), (4, "err_pos"), (5, "err_res"),
                   (6, "err_count"), (7, "err_crc"), (8, "err_gap")]:
    put(P, f"set x, {code}", name)
    put(P, "jmp err_common")
put(P, "mov isr, ~x", "err_common")
put(P, "push block")
put(P, "set flag, 2")
put(P, "jmp halt", "halt")

# ---------------- page 1: first slot of a pair. X = 5 - a
P = 1
for r in range(64):
    if r <= 5:
        put(P, f"jmp f_{r}")
    elif r <= 10:
        put(P, "jmp p1_err_pos")
    else:
        break
at(P, 11)
# T+6 entry; T+7..
put(P, "set y, CTX_SECOND5", "f_0")           # a = 5: its own second-slot table
put(P, "mov osr, y")                          # T+8
put(P, "set x, 5 [19]")                       # T+9..28  X0 = r + 5
put(P, "ljmp tail31")                         # T+29, T+30
for r in range(1, 6):
    a = 5 - r
    put(P, f"set y, {6 * a}", f"f_{r}")       # T+7  Y = 6a
    put(P, f"set x, {r + 5} [20]")            # T+8..28
    put(P, "ljmp tail31")                     # T+29, T+30
put(P, "ljmp err_pos", "p1_err_pos")
at(P, 63)
put(P, "jmp p1_err_pos")

# ---------------- page 2: second slot, a < 5. X = 5 - b, Y = 6a
P = 2
for r in range(11):
    put(P, f"jmp s_{r}" if r <= 5 else "jmp p2_err_pos")
for r in range(6):
    b = 5 - r
    put(P, f"set x, {b}", f"s_{r}")           # T+5
    put(P, "mov y, y + x")                    # T+6  Y = C = 6a + b
    put(P, f"set x, {r + 5}")                 # T+7  X0 for the next slot
    put(P, "jmp s_common")                    # T+8
put(P, "push iffull block", "s_common")       # T+9  push the symbol held (not CHECK)
put(P, "in y, 5")                             # T+10 hold this one (count 5)
put(P, "mov osr, y")                          # T+11
put(P, "out null, 11")                        # T+12
for i in range(5):
    put(P, "out null, 1")                     # T+13..17 CRC-5, bit 4 first
put(P, "mov crc, crc swap")                   # T+18
put(P, "mov y, crc")                          # T+19 symbols still allowed
put(P, "jmp y--, cnt_ok")                     # T+20
put(P, "ljmp err_count")                      # (27th symbol)
put(P, "mov crc, y", "cnt_ok")                # T+21
put(P, "mov crc, crc swap")                   # T+22
put(P, "set y, CTX_FIRST")                    # T+23
put(P, "mov osr, y [4]")                      # T+24..28
put(P, "ljmp tail31")                         # T+29, T+30
put(P, "ljmp err_pos", "p2_err_pos")
at(P, 63)
put(P, "jmp p2_err_pos")

# ---------------- page 3: second slot, a = 5: 30, 31, reserved, END
P = 3
for r in range(11):
    put(P, {5: "jmp s5_30", 4: "jmp s5_31", 3: "jmp p3_err_res", 2: "jmp p3_err_res",
            1: "jmp p3_err_res", 0: "jmp end3"}.get(r, "jmp p3_err_pos"))
for c, r in ((30, 5), (31, 4)):
    put(P, f"set y, {c}", f"s5_{c}")          # T+5
    put(P, f"set x, {r + 5}")                 # T+6
    put(P, "ljmp s_common")                   # T+7, T+8 -> T+9
put(P, "mov x, crc", "end3")                  # T+5  CRC over symbols + CHECK
put(P, "jmp !x, crc_ok")                      # T+6  must be 0
put(P, "ljmp err_crc")
put(P, "mov crc, crc swap", "crc_ok")         # T+7
put(P, "mov x, crc")                          # T+8  H = 26 - n
put(P, "mov crc, crc swap")                   # T+9
put(P, "set y, 25")                           # T+10
put(P, "skip x<y")                            # T+11 n >= 2
put(P, "jmp p3_err_count")                    # T+12 (skip cancels it)
put(P, "mov isr, ~null", "end_push")          # T+13 drop CHECK, trailer 0xFFFF
put(P, "push block")                          # T+14
put(P, "set y, CTX_GAP")                      # T+15
put(P, "mov osr, y")                          # T+16
put(P, "set x, 28 [13]")                      # T+17..30
put(P, "skip pin")                            # T+31
put(P, "jmp p3_err_width")                   # T+32
put(P, "nop [13]")                            # T+33..46
put(P, "jmp pin, p3_err_width")               # T+47
put(P, "clr flag, 0 [14]")                    # T+48..62 message closed
put(P, "jmp pin, p3_err_gap [15]")            # T+63..78
put(P, "jmp pin, p3_err_gap [16]")            # T+79..95
put(P, "nop")                                 # T+96
put(P, "ljmp segwait")                        # T+97, T+98 -> T+99
put(P, "ljmp err_res", "p3_err_res")
put(P, "ljmp err_pos", "p3_err_pos")
put(P, "ljmp err_width", "p3_err_width")
put(P, "ljmp err_gap", "p3_err_gap")
put(P, "ljmp err_count", "p3_err_count")
at(P, 63)
put(P, "jmp p3_err_pos")

def words(lines):
    return sum(2 if t.startswith("ljmp") else 1 for _, t in lines)


# addresses
addr, labels = {}, {}
for p in range(8):
    if not pages[p]:
        continue
    w = p * 64
    for lab, text in pages[p]:
        if lab:
            labels[lab] = w
        w += 2 if text.startswith("ljmp") else 1
    assert w <= (p + 1) * 64, f"page {p} overflows: {w - p * 64} words"

for c in ("CTX_FIRST", "CTX_SECOND", "CTX_SECOND5", "CTX_GAP"):
    assert labels[c.lower()] <= 31

out = ["; HEXPAIR receiver for Chronium (generated by gen_pasm.py; see NOTES.md)",
       "; engine 0, CLKDIV 0, IN_BASE 8, JMP_PIN 8 (LINE = ui_in[0]), TIMEOUT 98,",
       "; SHIFT: PUSH_THRESH 5, CRC_OUT, CRCPOLY 0x2800; RX DMA ch 0 to packet RAM",
       ".program hexpair_rx",
       ".trap trap"]
for c in ("CTX_FIRST", "CTX_SECOND", "CTX_SECOND5", "CTX_GAP"):
    out.append(f".define {c} {labels[c.lower()]}")
last = max(p for p in pages if pages[p])
for p in range(last + 1):
    lines = pages[p]
    n = words(lines)
    out.append(f"; ---- page {p}")
    for lab, text in lines:
        out.append((f"{lab}:" if lab else "").ljust(16) + text)
    if p < last:
        for _ in range(64 - n):
            out.append(" " * 16 + "nop")
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hexpair_rx.pasm"), "w").write(
    "\n".join(out) + "\n")
print("labels:", {k: v for k, v in labels.items() if not k.startswith("p")})
