"""Z80 CPU bus, as sigrok's "z80" decoder reads it.

PEMU engine 0 plays the Z80 CPU's bus side: for every machine cycle it puts
the data byte on D0-D7 and drives /M1, /RD, /WR, /MREQ and /IORQ with the
cycle's timing (z80_bus.pasm). The host only feeds one word per machine cycle
(data byte + cycle kind). The scenario draws random Z80 instructions from rng
(opcodes, prefixes, immediates, displacements, operand bytes), turns each into
the machine cycles a Z80 makes for it, and expects the decoder's "instr"
annotations (the disassembly) in order.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET, A_PIN_OE  # noqa: E402

M1, RD, WR, MREQ, IORQ = 0, 1, 2, 3, 4      # control pins (uio, idle released = high)
D0 = 7                                      # D0-D7 on pins 7-14
DIV = 5
DECODER = "z80"
CHANNELS = {**{f"d{i}": D0 + i for i in range(8)},
            "m1": M1, "rd": RD, "wr": WR, "mreq": MREQ, "iorq": IORQ}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "instr"

FETCH, MEMRD, MEMWR, IORD, IOWR = 2, 3, 4, 5, 6    # cycle kinds of z80_bus.pasm
N_INSTR = 60


# ---------------------------------------------------------------- disassembly
def H(v, w):
    """Assembler hex: w digits, a leading 0 if it would start with a letter."""
    s = format(v, f"0{w}X")
    return s if s[0].isdigit() else "0" + s


R8 = ["B", "C", "D", "E", "H", "L", "(HL)", "A"]
RP = ["BC", "DE", "HL", "SP"]
RP2 = ["BC", "DE", "HL", "AF"]
CC = ["NZ", "Z", "NC", "C", "PO", "PE", "P", "M"]
ALU = ["ADD A,", "ADC A,", "SUB ", "SBC A,", "AND ", "XOR ", "OR ", "CP "]
ROT = ["RLC", "RRC", "RL", "RR", "SLA", "SRA", "SLL", "SRL"]


def ins(text, dis=0, imm=0, reads=(), writes=()):
    """text may use {i} (immediate, formatted), {d} (signed displacement),
    {j} (displacement + 2). reads/writes: cycle kinds of the operand cycles."""
    return dict(text=text, dis=dis, imm=imm, reads=list(reads), writes=list(writes))


def main_op(op):
    x, y, z, p, q = op >> 6, (op >> 3) & 7, op & 7, (op >> 4) & 3, (op >> 3) & 1
    if x == 0:
        if z == 0:
            return [ins("NOP"), ins("EX AF,AF'"), ins("DJNZ ${j}", dis=1), ins("JR ${j}", dis=1),
                    *[ins(f"JR {CC[c]},${{j}}", dis=1) for c in range(4)]][y]
        if z == 1:
            return ins(f"LD {RP[p]},{{i}}h", imm=2) if q == 0 else ins(f"ADD HL,{RP[p]}")
        if z == 2:
            return [ins("LD (BC),A", writes=[MEMWR]), ins("LD A,(BC)", reads=[MEMRD]),
                    ins("LD (DE),A", writes=[MEMWR]), ins("LD A,(DE)", reads=[MEMRD]),
                    ins("LD ({i}h),HL", imm=2, writes=[MEMWR] * 2),
                    ins("LD HL,({i}h)", imm=2, reads=[MEMRD] * 2),
                    ins("LD ({i}h),A", imm=2, writes=[MEMWR]),
                    ins("LD A,({i}h)", imm=2, reads=[MEMRD])][y]
        if z == 3:
            return ins(f"{'DEC' if q else 'INC'} {RP[p]}")
        if z in (4, 5):
            m = "INC" if z == 4 else "DEC"
            if y == 6:
                return ins(f"{m} (HL)", reads=[MEMRD], writes=[MEMWR])
            return ins(f"{m} {R8[y]}")
        if z == 6:
            if y == 6:
                return ins("LD (HL),{i}h", imm=1, writes=[MEMWR])
            return ins(f"LD {R8[y]},{{i}}h", imm=1)
        return ins(["RLCA", "RRCA", "RLA", "RRA", "DAA", "CPL", "SCF", "CCF"][y])
    if x == 1:
        if op == 0x76:
            return ins("HALT")
        return ins(f"LD {R8[y]},{R8[z]}", reads=[MEMRD] if z == 6 else [],
                   writes=[MEMWR] if y == 6 else [])
    if x == 2:
        return ins(ALU[y] + R8[z], reads=[MEMRD] if z == 6 else [])
    if z == 0:
        return ins(f"RET {CC[y]}", reads=[MEMRD] * 2)
    if z == 1:
        if q == 0:
            return ins(f"POP {RP2[p]}", reads=[MEMRD] * 2)
        return [ins("RET", reads=[MEMRD] * 2), ins("EXX"), ins("JP (HL)"), ins("LD SP,HL")][p]
    if z == 2:
        return ins(f"JP {CC[y]},{{i}}h", imm=2)
    if z == 3:
        return [ins("JP {i}h", imm=2), None,
                ins("OUT ({i}h),A", imm=1, writes=[IOWR]),
                ins("IN A,({i}h)", imm=1, reads=[IORD]),
                None,                      # EX (SP),HL: see NOTES.md
                ins("EX DE,HL"), ins("DI"), ins("EI")][y]
    if z == 4:
        return ins(f"CALL {CC[y]},{{i}}h", imm=2, writes=[MEMWR] * 2)
    if z == 5:
        if q == 0:
            return ins(f"PUSH {RP2[p]}", writes=[MEMWR] * 2)
        return ins("CALL {i}h", imm=2, writes=[MEMWR] * 2) if p == 0 else None
    if z == 6:
        return ins(ALU[y] + "{i}h", imm=1)
    return ins(f"RST {H(y * 8, 2)}h", writes=[MEMWR] * 2)


def ed_op(op):
    x, y, z, p, q = op >> 6, (op >> 3) & 7, op & 7, (op >> 4) & 3, (op >> 3) & 1
    if x == 1:
        if z == 0:
            return ins("IN (C)" if y == 6 else f"IN {R8[y]},(C)", reads=[IORD])
        if z == 1:
            return ins(f"OUT (C),{'0' if y == 6 else R8[y]}", writes=[IOWR])
        if z == 2:
            return ins(f"{'ADC' if q else 'SBC'} HL,{RP[p]}")
        if z == 3:
            if q == 0:
                return ins(f"LD ({{i}}h),{RP[p]}", imm=2, writes=[MEMWR] * 2)
            return ins(f"LD {RP[p]},({{i}}h)", imm=2, reads=[MEMRD] * 2)
        if z == 4:
            return ins("NEG")
        if z == 5:
            return ins("RETI" if y == 1 else "RETN", reads=[MEMRD] * 2)
        if z == 6:
            return ins(["IM 0", "IM 0/1", "IM 1", "IM 2"][y & 3])
        return [ins("LD I,A"), ins("LD R,A"), ins("LD A,I"), ins("LD A,R"),
                ins("RRD", reads=[MEMRD], writes=[MEMWR]),
                ins("RLD", reads=[MEMRD], writes=[MEMWR]), None, None][y]
    if x == 2 and z <= 3 and y >= 4:
        name = [["LDI", "CPI", "INI", "OUTI"], ["LDD", "CPD", "IND", "OUTD"],
                ["LDIR", "CPIR", "INIR", "OTIR"], ["LDDR", "CPDR", "INDR", "OTDR"]][y - 4][z]
        rd, wr = [(MEMRD, MEMWR), (MEMRD, None), (IORD, MEMWR), (MEMRD, IOWR)][z]
        return ins(name, reads=[rd], writes=[wr] if wr else [])
    return None


def cb_op(op):
    x, y, z = op >> 6, (op >> 3) & 7, op & 7
    hl = z == 6
    if x == 0:
        return ins(f"{ROT[y]} {R8[z]}", reads=[MEMRD] * hl, writes=[MEMWR] * hl)
    m = ["", "BIT", "RES", "SET"][x]
    return ins(f"{m} {y},{R8[z]}", reads=[MEMRD] * hl, writes=[MEMWR] * (hl and x != 1))


def ddcb_op(op, r):
    x, y, z = op >> 6, (op >> 3) & 7, op & 7
    mem = f"({r}{{d}})"
    if x == 1:
        return ins(f"BIT {y},{mem}", reads=[MEMRD])
    head = ROT[y] if x == 0 else f"{['', '', 'RES', 'SET'][x]} {y},"
    head = head + " " if x == 0 else head
    tail = "" if z == 6 else "," + R8[z]
    return ins(head + mem + tail, reads=[MEMRD], writes=[MEMWR])


def index_op(op, r):
    """DD/FD table (only the opcodes the index prefix changes)."""
    x, y, z, p, q = op >> 6, (op >> 3) & 7, op & 7, (op >> 4) & 3, (op >> 3) & 1
    mem = f"({r}{{d}})"
    hl = {4: f"{r}h", 5: f"{r}l"}
    if op in (0x09, 0x19, 0x29, 0x39):
        return ins(f"ADD {r},{['BC', 'DE', r, 'SP'][p]}")
    fixed = {
        0x21: ins(f"LD {r},{{i}}h", imm=2),
        0x22: ins(f"LD ({{i}}h),{r}", imm=2, writes=[MEMWR] * 2),
        0x23: ins(f"INC {r}"), 0x2B: ins(f"DEC {r}"),
        0x2A: ins(f"LD {r},({{i}}h)", imm=2, reads=[MEMRD] * 2),
        0x24: ins(f"INC {r}h"), 0x25: ins(f"DEC {r}h"),
        0x2C: ins(f"INC {r}l"), 0x2D: ins(f"DEC {r}l"),
        0x26: ins(f"LD {r}h,{{i}}h", imm=1), 0x2E: ins(f"LD {r}l,{{i}}h", imm=1),
        0x34: ins(f"INC {mem}", dis=1, reads=[MEMRD], writes=[MEMWR]),
        0x35: ins(f"DEC {mem}", dis=1, reads=[MEMRD], writes=[MEMWR]),
        0x36: ins(f"LD {mem},{{i}}h", dis=1, imm=1, writes=[MEMWR]),
        0xE1: ins(f"POP {r}", reads=[MEMRD] * 2),
        0xE5: ins(f"PUSH {r}", writes=[MEMWR] * 2),
        0xE9: ins(f"JP ({r})"), 0xF9: ins(f"LD SP,{r}"),
    }
    if op in fixed:
        return fixed[op]
    if x == 1 and op != 0x76:
        if z == 6:
            return ins(f"LD {R8[y]},{mem}", dis=1, reads=[MEMRD])
        if y == 6:
            return ins(f"LD {mem},{R8[z]}", dis=1, writes=[MEMWR])
        if (y in (4, 5) or z in (4, 5)) and y != 6:
            dst = hl.get(y, R8[y])
            src = hl.get(z, R8[z])
            return ins(f"LD {dst},{src}")
        return None
    if x == 2:
        if z == 6:
            return ins(ALU[y] + mem, dis=1, reads=[MEMRD])
        if z in (4, 5):
            return ins(ALU[y] + hl[z])
    return None


def random_instruction(rng):
    """(fetch/operand byte sequence as [(kind, byte)], expected text)."""
    while True:
        group = rng.choice(["main"] * 6 + ["cb", "ed", "ix", "ixcb"])
        op = rng.randrange(256)
        r = rng.choice(["IX", "IY"])
        pre = {"IX": 0xDD, "IY": 0xFD}[r]
        if group == "main":
            if op in (0xCB, 0xDD, 0xED, 0xFD):
                continue
            d, prefix = main_op(op), []
        elif group == "cb":
            d, prefix = cb_op(op), [0xCB]
        elif group == "ed":
            d, prefix = ed_op(op), [0xED]
        elif group == "ix":
            d, prefix = index_op(op, r), [pre]
        else:
            d, prefix = ddcb_op(op, r), None
        if d is not None:
            break
    disp = rng.randrange(256)
    sdisp = disp - 256 if disp >= 128 else disp
    imm = rng.randrange(1 << (8 * d["imm"])) if d["imm"] else 0
    if prefix is None:                                 # DD CB d op
        cycles = [(FETCH, pre), (FETCH, 0xCB), (MEMRD, disp), (MEMRD, op)]
    else:
        cycles = [(FETCH, b) for b in prefix] + [(FETCH, op)]
        if d["dis"]:
            cycles.append((MEMRD, disp))
        for k in range(d["imm"]):
            cycles.append((MEMRD, (imm >> (8 * k)) & 0xFF))
    for kind in d["reads"]:
        cycles.append((kind, rng.randrange(256)))
    for kind in d["writes"]:
        cycles.append((kind, rng.randrange(256)))
    text = d["text"].format(i=H(imm, 2 * d["imm"]) if d["imm"] else "",
                            d=f"{sdisp:+d}", j=f"{sdisp + 2:+d}")
    return cycles, text


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "z80_bus.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=D0, out_count=8, set_base=0, set_count=5,
                       out_right=True, autopull=True, pull_thresh=11)
    await b.setup(0, prog, 0, cfg)
    ctrl = (1 << M1) | (1 << RD) | (1 << WR) | (1 << MREQ) | (1 << IORQ)
    await b.write(A_PIN_SET, ctrl)          # strobes inactive (high) before driving them
    await b.run(2)
    await b.write(A_PIN_OE, ctrl | (1 << D0))  # pins 8-14 are always driven
    await b.run(2)
    await b.start(1)

    words, want = [], []
    for _ in range(N_INSTR):
        cycles, text = random_instruction(rng)
        words += [byte | kind << 8 for kind, byte in cycles]
        want.append(text)
    # The decoder emits an instruction at the end of the machine cycle that
    # follows it, so the stream ends with one more opcode fetch (a NOP),
    # whose own text is never shown (nothing follows it).
    words.append(FETCH << 8 | 0x00)
    await b.send(0, words)
    await b.run(3000)                       # the last words still in the FIFO
    return want
