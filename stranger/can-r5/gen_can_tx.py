"""Generate can_tx.pasm (run once; the generated file is the hand-in).

    python3 stranger/can/gen_can_tx.py

Why a generator: the program is longer than one 64-word page, and the bit
sender `send` is a subroutine that returns with `mov pc, ~x`, which can only
return into its own page (X = 63 - offset, set by `set x, imm` with imm 0..31,
so return points sit at offsets 32..63). Each page gets its own copy of
`send`. "CALL ret sendP" expands to `set x, 63 - offset(ret)` + `jmp sendP`.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble  # noqa: E402


def send(p):
    return f"""
send{p}:                   ; emit OSR bits (OUT_RIGHT: bit 0 first) until the OSR is empty
    wait 1 flag, 0         ; the metronome's 100-clock tick
    mov pindirs, ~osr      ; drive the bit: 0 = dominant (pull low), 1 = release
    in osr, 1              ; history of sent bits (ISR, newest in bit 0)
    out null, 1            ; next bit; CRC_OUT feeds this (unstuffed) bit to the CRC
    mov y, isr             ; keep only the last 5 bits of the history
    mov isr, null
    in y, 5
    mov y, isr
    jmp !y, st1_{p}        ; five 0s: stuff a 1
    mov y, ~isr            ; ISR = ~h5 & 31: zero when the last five were 1s
    mov isr, null
    in y, 5
    mov y, isr
    jmp !y, st0_{p}        ; five 1s: stuff a 0
    mov y, ~isr            ; restore ISR = h5
    mov isr, null
    in y, 5
nxt{p}:
    jmp !osre, send{p}
    mov pc, ~x             ; return to offset 63 - X of this page
st1_{p}:
    set y, 1               ; stuff bit 1, history becomes 00001
    jmp stc{p}
st0_{p}:
    set y, 30              ; stuff bit 0, history becomes 11110
stc{p}:
    wait 1 flag, 0
    mov pindirs, ~y        ; bit 0 of Y is the stuff bit
    mov isr, y
    jmp nxt{p}
"""


PAGE0 = """
tail:                      ; entry (PC 0) and end of every frame: recessive from here
    wait 1 flag, 0
    set pindirs, 0         ; release: CRC delimiter (or idle at start-up)
    set y, 12
tl:
    wait 1 flag, 0         ; 13 more recessive bits: ACK, ACK delim, EOF x7, intermission x3, +1
    jmp y--, tl
idle:
    pull                   ; w0 = ext | rtr << 1 | len << 2
    out x, 1               ; X = ext
    out y, 1               ; Y = rtr
    in x, 1                ; S = ext << 15 | rtr << 6 | len (built in ISR)
    in null, 8
    in y, 1
    in null, 2
    out y, 4               ; Y = len (= DLC)
    in y, 4
    mov crc, isr
    mov crc, crc swap      ; H = S (stash), V = old H
    mov crc, null          ; CRC register = 0
    set y, 31
    mov isr, y             ; stuffing history: 11111 (bus idle)
    mov osr, null
    out null, 15           ; OSR: one 0 bit = SOF
    clr flag, 0            ; SOF on a fresh metronome tick
    jmp !x, bsof
    ljmp esof
bsof:
    CALL b1 send0          ; SOF
""" + send(0) + """
b1:
    pull                   ; base id (11 bits)
    mov osr, ::osr
    out null, 5
    CALL bctl send0        ; ID-10..ID-0
bctl:
    ljmp ctl
"""

PAGE1 = """
esof:
    CALL e1 send1          ; SOF
""" + send(1) + """
    PADTO 32
e1:
    pull                   ; id >> 18 (11 bits)
    mov osr, ::osr
    out null, 5
    CALL e2 send1          ; ID-28..ID-18
e2:
    mov osr, ~null
    out null, 14
    CALL e3 send1          ; SRR = 1, IDE = 1
e3:
    pull                   ; (id >> 16) & 3
    mov osr, ::osr
    out null, 14
    CALL e4 send1          ; ID-17, ID-16
e4:
    pull                   ; id & 0xFFFF
    mov osr, ::osr
    CALL ectl send1        ; ID-15..ID-0
ectl:
    ljmp ctl
"""

PAGE2 = """
ctl:
    mov crc, crc swap      ; V = S, H = running CRC
    mov osr, crc
    out x, 4               ; X = len
    mov osr, ::crc         ; OSR = bitrev(S)
    mov crc, x
    mov crc, crc swap      ; V = running CRC, H = len (bytes left)
    out null, 9            ; 7 bits left: RTR, 0, 0, DLC3..DLC0
    CALL dl send2          ; RTR, IDE/r1 = 0, r0 = 0, DLC
""" + send(2) + """
dl:
    mov crc, crc swap      ; V = bytes left
    mov x, crc
    jmp x--, dbyte
    mov crc, crc swap      ; none left: V = running CRC
    jmp crcs
dbyte:
    mov crc, x
    mov crc, crc swap      ; H = bytes left - 1, V = running CRC
    pull                   ; one data byte
    mov osr, ::osr
    out null, 8
    CALL dl send2          ; 8 data bits, MSB first
crcs:
    mov x, ::crc           ; X bits 0..14 = CRC-15 MSB first (V is left-justified)
    mov x, x + x
    mov osr, x
    out null, 1            ; OSR = those 15 bits, count 1 (this OUT feeds a spent CRC)
    CALL fin send2         ; CRC sequence (+ a stuff bit if its last 5 are equal)
fin:
    ljmp tail
"""


def expand(text, ret_offsets):
    out = []
    for line in text.splitlines():
        code = re.split(r";|//", line, maxsplit=1)[0].strip()
        m = re.match(r"CALL\s+(\w+)\s+(\w+)$", code)
        if m:
            off = ret_offsets.get(m.group(1), 63)
            out.append(f"    set x, {63 - off}      ; return to {m.group(1)}")
            out.append(f"    jmp {m.group(2)}")
        else:
            out.append(line)
    return out


def count_words(lines):
    n = 0
    for line in lines:
        code = re.split(r";|//", line, maxsplit=1)[0].strip()
        code = re.sub(r"^\w+:\s*", "", code)
        if not code or code.startswith("."):
            continue
        n += 2 if code.startswith("ljmp") else 1
    return n


def layout(ret_offsets):
    src = [".program can_tx", "; GENERATED by gen_can_tx.py - edit that, not this"]
    for p, page in enumerate((PAGE0, PAGE1, PAGE2)):
        lines = expand(page, ret_offsets)
        body = []
        for line in lines:
            m = re.match(r"\s*PADTO\s+(\d+)", line)
            if m:
                n = count_words(body)
                body += ["    nop                ; pad (unreachable)"] * (int(m.group(1)) - n)
            else:
                body.append(line)
        n = count_words(body)
        assert n <= 64, (p, n)
        if p < 2:
            body += ["    nop                ; pad (unreachable)"] * (64 - n)
        src += [f"; ---------------- page {p} ----------------"] + body
    return "\n".join(src) + "\n"


def main():
    text = layout({})
    prog = assemble(text)
    offs = {k: v & 63 for k, v in prog.labels.items()}
    text = layout(offs)
    prog = assemble(text)
    # check every return point: same page as its call, offset 32..63
    for line in text.splitlines():
        m = re.search(r"set x, (\d+)\s+; return to (\w+)", line)
        if m:
            off = prog.labels[m.group(2)] & 63
            assert 63 - int(m.group(1)) == off and off >= 32, (m.group(2), off)
    path = os.path.join(HERE, "can_tx.pasm")
    with open(path, "w") as f:
        f.write(text)
    print(f"{path}: {len(prog)} words; labels:",
          {k: v for k, v in prog.labels.items() if not k.startswith(("st", "nxt"))})


if __name__ == "__main__":
    main()
