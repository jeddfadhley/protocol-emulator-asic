"""Generates dcf77_enc.pasm (engine 1, the encoder). Not used at run time:
handin.py loads the generated .pasm. Kept so the repetitive blocks can be
checked. Run: python3 gen_enc.py > dcf77_enc.pasm

Flags shared with engine 0 (dcf77_mark.pasm):
  flag 0  VALID  the symbol in flags 1, 2 is ready (engine 0 clears it)
  flag 1  MARK   this second has a mark
  flag 2  LONG   the mark is a 1 (0.2 s), else a 0 (0.1 s)
  flag 3  ACK    engine 0 has read flags 1, 2: the next symbol may be written
"""
import sys

out = []          # (label or None, text)


def emit(text, label=None):
    out.append((label, text))


def words(t):
    if t.startswith("."):
        return 0
    return 2 if t.startswith("ljmp") else 1


def block(lines):
    """A group of instructions containing a jump loop: keep it in one page."""
    global out
    size = sum(words(t) for lab, t in lines)
    here = sum(words(t) for lab, t in out)
    if here // 64 != (here + size - 1) // 64:
        for _ in range(64 - here % 64):
            emit("nop                     ; pad: keep the next loop in one page")
    out += lines


def bitloop(lab, nbits, comment):
    """Emit nbits from OSR, LSB first (OUT_RIGHT), one second each."""
    return [
        (None, f"set x, {nbits - 1}             ; {comment}"),
        (lab, "wait 1 flag 3"),
        (None, "clr flag, 2"),
        (None, "out y, 1                ; the bit (also fed to the parity CRC)"),
        (None, f"jmp !y, {lab}_s"),
        (None, "set flag, 2"),
        (f"{lab}_s", "set flag, 0"),
        (None, f"jmp x--, {lab}"),
    ]


def bcd(lab, tens_bits, comment):
    """Pull a binary field 0-99, send it as BCD: 4 ones bits then tens_bits."""
    lines = [
        (None, f"pull block              ; {comment} (binary, from the host)"),
        (None, "set x, 9"),
        (None, "mov isr, ~x             ; ISR = -10"),
        (None, "mov x, osr              ; X = value"),
        (None, "set y, 0                ; Y = tens"),
        (f"{lab}_div", "mov osr, x              ; keep the value before the subtraction"),
        (None, "mov x, x + isr          ; X -= 10"),
        (None, "skip !xneg"),
        (None, f"jmp {lab}_done          ; went negative: OSR holds the ones digit"),
        (None, "mov y, ~y               ; Y += 1 (~, decrement, ~)"),
        (None, f"jmp y--, {lab}_i"),
        (f"{lab}_i", "mov y, ~y"),
        (None, f"jmp {lab}_div"),
        (f"{lab}_done", "mov isr, y              ; tens digit"),
    ]
    lines += bitloop(f"{lab}_o", 4, f"{comment}: ones, weights 1 2 4 8")
    lines.append((None, "mov osr, isr            ; tens digit to OSR"))
    lines += bitloop(f"{lab}_t", tens_bits, f"{comment}: tens, weights 10 ...")
    return lines


def parity(lab, comment):
    return [
        (None, f"wait 1 flag 3           ; {comment}: even parity"),
        (None, "mov x, crc              ; CRC bit 15 = XOR of the bits since the reset"),
        (None, "clr flag, 2"),
        (None, "skip !xneg"),
        (None, "set flag, 2"),
        (None, "set flag, 0"),
        (None, "mov crc, null           ; next parity group starts"),
    ]


emit(".program dcf77_enc")
emit("pull block              ; first message's special field: wait for the host", "start")
block([
    (None, "set x, 2                ; 3 s of full carrier before the lead-in mark"),
    ("lead", "wait 1 flag 3"),
    (None, "clr flag, 1"),
    (None, "set flag, 0"),
    (None, "jmp x--, lead"),
])
emit("wait 1 flag 3           ; lead-in mark (second 58 of the minute before): a 0")
emit("set flag, 1")
emit("clr flag, 2")
emit("set flag, 0")
emit("wait 1 flag 3           ; second 59 of the minute before: no mark")
emit("clr flag, 1")
emit("set flag, 0")
emit("ljmp msg")
emit(".wrap_target")
emit("pull block              ; special field (14 bits)", "next")
emit("wait 1 flag 3           ; second 0: always 0", "msg")
emit("set flag, 1")
emit("clr flag, 2")
emit("set flag, 0")
block(bitloop("sp", 14, "seconds 1-14: special, bit 0 first"))
emit("pull block              ; call | A1 << 1 | cest << 2 | leap << 3")
block(bitloop("fl", 3, "seconds 15-17: call, A1, Z1 = cest"))
block([
    (None, "wait 1 flag 3           ; second 18: Z2 = not cest (Y still holds cest)"),
    (None, "set flag, 2"),
    (None, "jmp !y, z2"),
    (None, "clr flag, 2"),
    ("z2", "set flag, 0"),
])
block(bitloop("a2", 1, "second 19: A2 = leap_announce"))
emit("wait 1 flag 3           ; second 20: always 1")
emit("set flag, 2")
emit("set flag, 0")
emit("mov crc, null           ; parity P1 covers seconds 21-27")


def bcd_block(lab, tens_bits, comment):
    lines = bcd(lab, tens_bits, comment)
    block(lines)


bcd_block("mi", 3, "seconds 21-27: minute")
block(parity("p1", "second 28: P1"))
bcd_block("ho", 2, "seconds 29-34: hour")
block(parity("p2", "second 35: P2"))
bcd_block("da", 2, "seconds 36-41: day")
emit("pull block              ; weekday 1-7")
block(bitloop("wd", 3, "seconds 42-44: weekday, binary"))
bcd_block("mo", 1, "seconds 45-49: month")
bcd_block("ye", 4, "seconds 50-57: year")
block(parity("p3", "second 58: P3"))
emit("wait 1 flag 3           ; second 59: no mark (minute marker)")
emit("clr flag, 1")
emit("set flag, 0")
emit(".wrap")

for lab, t in out:
    if lab:
        print(f"{lab}:")
    print(("    " if not t.startswith(".") else "") + t)
