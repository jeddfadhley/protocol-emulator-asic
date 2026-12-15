"""Generates seesaw_rx.pasm (the SEESAW receiver) from a state table.

Not used at run time: handin.py loads the generated seesaw_rx.pasm.
    python3 stranger/f07b/gen_pasm.py      (writes seesaw_rx.pasm next to it)

Pins: A = pin 8 (IN_BASE, wait index 0), B = pin 9 (JMP_PIN).
Every state knows the current wire w, the edge count k of the burst so far
and B's level b; it waits "A changes OR B leaves b" (wait any edge 0 + wake),
with a timeout (trap) for the end of a frame.
Registers: X = 1 during a frame (source of 1-bits), 0 = "valid end seen";
Y = 62 - digits; ISR = output bytes (autopush at 8); CRC = CRC-8 << 8;
OSR = scratch.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = 64

blocks = []          # list of (label, [instr]) ; instr = str or ("J", cond, target)


def J(target, cond=""):
    return ("J", cond, target)


def wait_lines(b, timeout=True):
    return ["wake " + ("!pin" if b else "pin"),
            "wait any edge 0" + (" timeout" if timeout else "")]


def name(kind, w, k, b):
    return f"{kind}_{w}{k}_{b}"


todo, seen = [], set()


def want(lbl):
    if lbl not in seen:
        seen.add(lbl)
        todo.append(lbl)
    return lbl


def digit_bits(d):
    return ["in x, 1" if (d >> s) & 1 else "in null, 1" for s in (1, 0)]


def state_block(lbl):
    kind, rest = lbl.split("_", 1)
    wk, b = rest.split("_")
    w, k, b = wk[0], int(wk[1]), int(b)
    other = "B" if w == "A" else "A"
    # levels of B after a same-wire edge / an other-wire edge
    b_same = b if w == "A" else 1 - b
    b_other = 1 - b if w == "A" else b
    # code for "edge on wire w" (same) and "edge on the other wire"
    if kind == "D":
        same = [J(want(name("D", w, k + 1, b_same) if k < 4 else name("E1", w, 5, b_same)))]
        other_c = digit_bits(k - 1) + [("JY", "", name("D", other, 1, b_other))]
        want(name("D", other, 1, b_other))
    elif kind == "E1":
        same = [J(want(name("E1", w, 6, b_same)))] if k == 5 else [J("err")]
        other_c = [J(want(name("E2", other, 1, b_other)))]
    else:  # E2: burst j+1
        if k < 4:
            same = [J(want(name("E2", w, k + 1, b_same)))]
        elif k == 4:
            same = ["set x, 0", J(want(name("E2", w, 5, b_same)))]
        elif k == 5:
            same = [J(want(name("E2", w, 6, b_same)))]
        else:
            same = [J("err")]
        other_c = [J("err")]
    a_edge, b_edge = (same, other_c) if w == "A" else (other_c, same)
    body = wait_lines(b)
    if b == 0:      # B now 1 -> B edge
        body += [J(lbl + "_b", "pin")] + a_edge
    else:           # B still 1 -> A edge
        body += [J(lbl + "_b", "pin")] + b_edge
    blocks.append((lbl, body))
    blocks.append((lbl + "_b", b_edge if b == 0 else a_edge))


# ---- fixed parts -------------------------------------------------------
blocks.append(("init", [
    "mov osr, ~null",
    "out null, 8          ; OSR = 0x00FF (OUT_RIGHT)",
    "mov crc, ::osr       ; CRC = 0xFF00: CRC-8 init 0xFF, left-justified",
    "mov isr, null",
    "in null, 1           ; 4 zero bits: T is the byte 0000TTTT (ISR pad + CRC)",
    "in null, 1",
    "in null, 1",
    "in null, 1",
    "set y, 31",
    "mov y, y + y         ; Y = 62 - digits",
    "set x, 1             ; X = 1: frame not ended validly; source of 1-bits",
    J("idle_1", "pin"),
]))
blocks.append(("idle_0", wait_lines(0, False) + [J("err", "pin"), J(want("D_A1_0"))]))
blocks.append(("idle_1", wait_lines(1, False) + [J(want("D_A1_1"), "pin"), J("err")]))
blocks.append(("err", ["set x, 1", J("skip_0")]))
blocks.append(("skip_0", [J("skip_1", "pin")] + wait_lines(0) + [J("skip_0")]))
blocks.append(("skip_1", wait_lines(1) + [J("skip_0")]))
blocks.append(("trap", [
    J("chk1", "!x"),
    J("bad"),
]))
blocks.append(("chk1", [
    "mov osr, pins       ; bit0 = A, bit1 = B: both must be 0",
    "out x, 2",
    J("chk2", "!x"),
    J("bad"),
]))
blocks.append(("chk2", [
    "mov osr, y          ; Y = 62 - D: D = 2 mod 4 <=> Y = 0 mod 4",
    "out x, 2",
    J("chk3", "!x"),
    J("bad"),
]))
blocks.append(("chk3", [
    "set x, 28",
    "mov x, x + x        ; 56: D >= 6 <=> Y <= 56 (D > 62 wraps Y high)",
    "skip x>=y",
    J("bad"),
    "mov x, crc          ; CRC over T, data, C: 0 when C is right",
    J("good", "!x"),
]))
blocks.append(("bad", [
    "set x, 1",
    "mov isr, ~x         ; trailer 0xFFFE: frame rejected",
    "push",
    J("init"),
]))
blocks.append(("good", [
    "mov isr, ~null      ; trailer 0xFFFF: frame good",
    "push",
    J("init"),
]))

while todo:
    state_block(todo.pop(0))


# ---- layout: jmp within a page, ljmp across pages ------------------------
def expand(far):
    """far: set of (block index, instr index) jumps that need ljmp.
    Returns lines (label, text, size) and addresses of labels."""
    addr, labels, out = 0, {}, []
    for bi, (lbl, body) in enumerate(blocks):
        labels[lbl] = addr
        out.append((lbl + ":", None, 0))
        for ii, ins in enumerate(body):
            if isinstance(ins, str):
                out.append((None, ins, 1, None))
                addr += 1
            elif ins[0] == "J":
                n = 2 if (bi, ii) in far else 1
                out.append((None, ins, n, (bi, ii)))
                addr += n
            else:  # JY: count a digit; jump to target either way
                n = 2 if (bi, ii) in far else 1
                out.append((None, ins, 2 * n, (bi, ii)))
                addr += 2 * n
    return out, labels, addr


far = set()
while True:
    out, labels, size = expand(far)
    addr, new = 0, set(far)
    for item in out:
        if item[1] is None:
            continue
        _, ins, n, *key = item
        if not isinstance(ins, str):
            tgt = ins[2]
            ends = [addr + n - 1] if ins[0] == "J" else [addr + n // 2 - 1, addr + n - 1]
            if any(e // PAGE != labels[tgt] // PAGE for e in ends):
                new.add(key[0])
        addr += n
    if new == far:
        break
    far = new

text = [f"; SEESAW receiver, generated by gen_pasm.py: {size} words",
        ".program seesaw_rx", ".trap trap"]
for item in out:
    if item[1] is None:
        text.append(item[0])
        continue
    _, ins, n, *key = item
    if isinstance(ins, str):
        text.append("    " + ins)
        continue
    j = "ljmp" if key[0] in far else "jmp"
    if ins[0] == "J":
        c = ins[1] + ", " if ins[1] else ""
        text.append(f"    {j} {c}{ins[2]}")
    else:
        text.append(f"    {j} y--, {ins[1]}" if False else f"    {j} y--, {ins[2]}   ; count the digit")
        text.append(f"    {j} {ins[2]}")
with open(os.path.join(HERE, "seesaw_rx.pasm"), "w") as f:
    f.write("\n".join(text) + "\n")
print(size, "words,", len(seen), "states,", len(far), "far jumps")
