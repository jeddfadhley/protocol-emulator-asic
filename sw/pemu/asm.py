"""PEMU assembler.

Syntax (see docs/programming.md):

    .program uart_tx
    .side_set 1                 ; or ".side_set 1 pindirs"
    .define BITS 7
    .wrap_target
        pull            side 1 [7]
        set x, BITS     side 0 [7]
    bitloop:
        out pins, 1
        jmp x--, bitloop       [6]
    .wrap

Comments start with ';' or '//'. Numbers may be decimal, 0x hex or 0b binary.
"""

import re
import sys
from dataclasses import dataclass, field

JMP_CONDS = {"": 0, "!x": 1, "x--": 2, "!y": 3, "y--": 4, "x!=y": 5, "pin": 6, "!osre": 7}
WAIT_SRCS = {"gpio": 0, "pin": 1, "flag": 2, "edge": 3}
SOURCES = {"pins": 0, "x": 1, "y": 2, "null": 3, "crc": 4, "time": 5, "isr": 6, "osr": 7}
OUT_DSTS = {"pins": 0, "x": 1, "y": 2, "null": 3, "pindirs": 4, "pc": 5, "isr": 6}
MOV_DSTS = {"pins": 0, "x": 1, "y": 2, "crc": 3, "pindirs": 4, "pc": 5, "isr": 6, "osr": 7}
SET_DSTS = {"pins": 0, "x": 1, "y": 2, "pindirs": 4}
SET_WAKE, SET_SKIP = 5, 6  # v4: SET destinations 5 and 6 take a condition code
SET_PAGE = 7  # v5: `page n`, a NOP in v4
# v5 stage 3: the shared MAC, op 4 with bit 4 set (docs/isa.md section 8)
MAC_CMDS = {"pa": 0, "pb": 1, "pw": 2, "cfg": 3, "bias": 4, "run": 5, "wr": 6, "inc": 7, "rd": 8,
            "mula": 9, "mul": 10, "macc": 11, "log": 12, "give": 13}
MAC_RESULTS = {"res": 0, "acc0": 1, "acc1": 2, "acc2": 3, "rdq": 4, "lgq": 5}
MPUT_SRCS = {"x": 0, "y": 1, "time": 2, "isr": 3}
MGET_DSTS = {"x": 0, "y": 1, "isr": 2, "osr": 3}
# Conditions for skip and wake (v4): [4] negates, [3:0] selects.
CONDS = {"x<y": 0, "x==y": 1, "xneg": 2, "xodd": 3, "txdata": 4, "rxfull": 5,
         "pin": 6, "osre": 7}
COND_ALIASES = {"x>=y": "!x<y", "x!=y": "!x==y"}

OP_JMP, OP_WAIT, OP_IN, OP_OUT, OP_PUSHPULL, OP_MOV, OP_JMP_HI, OP_SET = range(8)
MAX_WORDS = 512  # v5: one engine's instruction memory, 8 pages of 64 words
PAGE_WORDS = 64


class AsmError(Exception):
    pass


@dataclass
class Program:
    name: str
    code: list
    labels: dict
    wrap_bottom: int
    wrap_top: int
    side_count: int = 0
    side_pindir: bool = False
    trap: int = 0
    defines: dict = field(default_factory=dict)

    def __post_init__(self):
        for directive, pc in ((".trap", self.trap), (".wrap_target", self.wrap_bottom),
                              (".wrap", self.wrap_top)):
            if not 0 <= pc < MAX_WORDS:
                raise AsmError(f"{directive} address {pc} is outside 0..{MAX_WORDS - 1}")

    def __len__(self):
        return len(self.code)

    def prog_reg(self, origin):
        """Value for the engine PROG register when loaded at `origin`
        (a multiple of 4)."""
        if origin % 4:
            raise ValueError("origin must be a multiple of 4")
        return (origin >> 2 & 15) | (self.wrap_bottom & 63) << 4 | (self.wrap_top & 63) << 10

    def trap_reg(self):
        """Value for the engine TRAP register (v5: with the wrap points' page
        bits; for a program of up to 64 words it is just the trap address)."""
        return (self.trap & 511) | ((self.wrap_top >> 6) & 7) << 9 | ((self.wrap_bottom >> 6) & 7) << 12


def _num(tok, defines, labels=None):
    tok = tok.strip()
    if labels is not None and tok in labels:
        return labels[tok]
    if tok in defines:
        return defines[tok]
    try:
        return int(tok, 0)
    except ValueError:
        raise AsmError(f"bad number or unknown symbol '{tok}'") from None


def _count(tok, defines, what):
    n = _num(tok, defines)
    if not 1 <= n <= 16:
        raise AsmError(f"{what} bit count must be 1-16, got {n}")
    return n & 15


def _cond(text, defines):
    """Condition code for skip/wake: 'x<y', '!pin', 'flag 3', 'x>=y', ..."""
    t = " ".join(text.split())
    t = COND_ALIASES.get(t.replace(" ", "").lower(), t)
    neg = t.startswith("!")
    if neg:
        t = t[1:].strip()
    if t.lower().startswith("flag"):
        idx = _num(t[4:], defines)   # keeps its case: it may be a .define
        if not 0 <= idx < 8:
            raise AsmError("flag index must be 0-7")
        code = 8 + idx
    elif t.replace(" ", "").lower() in CONDS:
        code = CONDS[t.replace(" ", "").lower()]
    else:
        raise AsmError(f"unknown condition '{text}'")
    return code | (16 if neg else 0)


def cond_name(code):
    """Canonical spelling of a condition code."""
    sel = code & 15
    name = f"flag {sel - 8}" if sel >= 8 else {v: k for k, v in CONDS.items()}[sel]
    if code & 16:
        return {"x<y": "x>=y", "x==y": "x!=y"}.get(name, "!" + name)
    return name


def assemble(source, name=None):
    """Assemble one program from source text. Returns a Program."""
    defines = {}
    labels = {}
    side_count = 0
    side_pindir = False
    wrap_bottom = None
    wrap_top = None
    trap_label = None
    prog_name = name or "program"
    lines = []  # (lineno, text)

    # Pass 1: directives, labels, instruction lines.
    for lineno, raw in enumerate(source.splitlines(), 1):
        text = re.split(r";|//", raw, maxsplit=1)[0].strip()
        if not text:
            continue
        try:
            while True:
                m = re.match(r"^([A-Za-z_]\w*):\s*(.*)$", text)
                if not m:
                    break
                if m.group(1) in labels:
                    raise AsmError(f"duplicate label '{m.group(1)}'")
                labels[m.group(1)] = len(lines)
                text = m.group(2)
            if not text:
                continue
            if text.startswith(".") and not text.lower().startswith(".word"):
                parts = text.split()
                d = parts[0].lower()
                if d == ".program":
                    prog_name = parts[1]
                elif d == ".side_set":
                    side_count = _num(parts[1], defines)
                    if not 0 <= side_count <= 3:
                        raise AsmError("side_set count must be 0-3")
                    side_pindir = len(parts) > 2 and parts[2].lower() == "pindirs"
                elif d == ".define":
                    defines[parts[1]] = _num(parts[2], defines)
                elif d == ".wrap_target":
                    wrap_bottom = len(lines)
                elif d == ".wrap":
                    if not lines:
                        raise AsmError(".wrap before any instruction")
                    wrap_top = len(lines) - 1
                elif d == ".pipelined":
                    pass  # source declares it has been timed for the pipelined ISA
                elif d == ".trap":
                    trap_label = parts[1]
                else:
                    raise AsmError(f"unknown directive {d}")
                continue
            lines.append((lineno, text))
            if text.split()[0].lower() == "ljmp":
                lines.append((lineno, None))  # ljmp is two words: page, jmp
        except (AsmError, IndexError) as exc:
            raise AsmError(f"line {lineno}: {exc}") from None

    if len(lines) > MAX_WORDS:
        raise AsmError(f"program is {len(lines)} instructions; the limit is {MAX_WORDS}")

    # Pass 2: encode.
    code = []
    for lineno, text in lines:
        if text is None:
            continue
        try:
            code.extend(_encode(text, defines, labels, side_count, len(code)))
        except (AsmError, IndexError, KeyError) as exc:
            raise AsmError(f"line {lineno}: {exc}: '{text}'") from None

    trap = 0
    if trap_label is not None:
        trap = _num(trap_label, defines, labels)

    return Program(
        name=prog_name,
        code=code,
        labels=labels,
        wrap_bottom=0 if wrap_bottom is None else wrap_bottom,
        wrap_top=max(0, len(code) - 1) if wrap_top is None else wrap_top,
        side_count=side_count,
        side_pindir=side_pindir,
        trap=trap,
        defines=defines,
    )


def _encode(text, defines, labels, side_count, here=0):
    """One source line to its instruction words (two for ljmp)."""
    if text.lower().startswith(".word"):  # raw instruction word
        w = _num(text[5:], defines)
        if not 0 <= w < 1 << 16:
            raise AsmError(".word value out of range")
        return [w]
    # Strip the optional "[delay]" and "side v" suffixes.
    delay = 0
    m = re.search(r"\[([^\]]+)\]\s*$", text)
    if m:
        delay = _num(m.group(1), defines)
        text = text[: m.start()].strip()
    side = None
    m = re.search(r"\bside\s+(\S+)\s*$", text)
    if m:
        side = _num(m.group(1), defines)
        text = text[: m.start()].strip()
    m = re.search(r"\[([^\]]+)\]\s*$", text)  # also allow "[d] side v"
    if m:
        delay = _num(m.group(1), defines)
        text = text[: m.start()].strip()

    max_delay = (1 << (5 - side_count)) - 1
    if not 0 <= delay <= max_delay:
        raise AsmError(f"delay {delay} out of range 0-{max_delay}")
    if side_count:
        if side is None:
            raise AsmError("side-set value required (.side_set is in use)")
        if not 0 <= side < (1 << side_count):
            raise AsmError(f"side value {side} does not fit in {side_count} bits")
        sd = (side << (5 - side_count)) | delay
    else:
        if side is not None:
            raise AsmError("'side' used without .side_set")
        sd = delay

    mnem, _, rest = text.partition(" ")
    mnem = mnem.lower()
    args = [a.strip() for a in rest.split(",")] if rest.strip() else []
    if mnem == "ljmp":  # v5: page + jmp, to any address (one extra tick)
        addr = _num(args[-1], defines, labels)
        if not 0 <= addr < MAX_WORDS:
            raise AsmError("jump target out of range")
        op, operand = _operands("jmp", args[:-1] + [str(addr & 63)], "", defines, {}, here)
        page = (OP_SET << 13) | ((sd & ~((1 << (5 - side_count)) - 1)) << 8) | SET_PAGE << 5 | addr >> 6
        return [page, (op << 13) | (sd << 8) | operand]
    op, operand = _operands(mnem, args, rest.strip(), defines, labels, here)
    return [(op << 13) | (sd << 8) | operand]


def _operands(mnem, args, rest, defines, labels, here=0):
    if mnem == "nop":
        return OP_MOV, (MOV_DSTS["y"] << 5) | SOURCES["y"]

    if mnem == "jmp":
        if len(args) == 1:
            cond, target = "", args[0]
        else:
            cond, target = args[0].lower().replace(" ", ""), args[1]
        if cond not in JMP_CONDS:
            raise AsmError(f"unknown jmp condition '{cond}'")
        addr = _num(target, defines, labels)
        if target in labels:  # v5: a label must be in the jump's own page
            if addr >> 6 != here >> 6:
                raise AsmError("jump target in another page (use ljmp)")
            addr &= 63
        if not 0 <= addr < PAGE_WORDS:
            raise AsmError("jump target out of range")
        # The opcode carries the target's top bit: op 6 jumps to 32-63.
        return (OP_JMP_HI if addr & 32 else OP_JMP), (JMP_CONDS[cond] << 5) | (addr & 31)

    if mnem == "wait":
        toks = rest.replace(",", " ").split()
        timeout = toks[-1].lower() == "timeout"
        if timeout:
            toks = toks[:-1]
        if len(toks) != 3:
            raise AsmError("expected 'wait <0|1|any> <gpio|pin|flag|edge> <index> [timeout]'")
        src = WAIT_SRCS[toks[1].lower()]
        idx = _num(toks[2], defines)
        if not 0 <= idx < (8 if src in (2, 3) else 16):
            raise AsmError("wait index out of range")
        if toks[0].lower() == "any":
            if src != 3:
                raise AsmError("'any' only applies to edge waits")
            pol, idx = 0, idx | 8
        else:
            pol = _num(toks[0], defines)
            if pol not in (0, 1):
                raise AsmError("wait polarity must be 0 or 1")
        return OP_WAIT, (pol << 7) | (src << 5) | (int(timeout) << 4) | idx

    if mnem == "in":
        src = SOURCES[args[0].lower()]
        return OP_IN, (src << 5) | _count(args[1], defines, "in")

    if mnem == "out":
        dst = OUT_DSTS[args[0].lower()]
        return OP_OUT, (dst << 5) | _count(args[1], defines, "out")

    if mnem in ("push", "pull"):
        toks = [t.lower() for t in rest.split()]
        cond_word = "iffull" if mnem == "push" else "ifempty"
        block = 1
        cond = 0
        for t in toks:
            if t == cond_word:
                cond = 1
            elif t == "block":
                block = 1
            elif t == "noblock":
                block = 0
            else:
                raise AsmError(f"unexpected '{t}'")
        return OP_PUSHPULL, ((mnem == "pull") << 7) | (cond << 6) | (block << 5)

    if mnem in ("mput", "mget"):  # v5 stage 3: mput mac.run, x / mget x, mac.res
        if len(args) != 2:
            raise AsmError(f"expected '{mnem} {'mac.<cmd>, <src>' if mnem == 'mput' else '<dst>, mac.<result>'}'")
        reg, other = (args[0], args[1]) if mnem == "mput" else (args[1], args[0])
        names = MAC_CMDS if mnem == "mput" else MAC_RESULTS
        r = reg.lower()
        r = r[4:] if r.startswith("mac.") else r
        idx = names[r] if r in names else _num(reg, defines)
        if not 0 <= idx < 16:
            raise AsmError("MAC index must be 0-15")
        regs = MPUT_SRCS if mnem == "mput" else MGET_DSTS
        if other.lower() not in regs:
            raise AsmError(f"{mnem} {'source' if mnem == 'mput' else 'destination'} must be one of "
                           + ", ".join(regs))
        return OP_PUSHPULL, ((mnem == "mget") << 7) | (regs[other.lower()] << 5) | 16 | idx

    if mnem == "page":  # v5: the next instruction's jump goes to this page
        n = _num(rest, defines)
        if not 0 <= n < MAX_WORDS // PAGE_WORDS:
            raise AsmError("page must be 0-7")
        return OP_SET, SET_PAGE << 5 | n

    if mnem in ("skip", "wake"):
        if not rest:
            raise AsmError(f"{mnem} needs a condition")
        return OP_SET, ((SET_SKIP if mnem == "skip" else SET_WAKE) << 5) | _cond(rest, defines)

    if mnem == "mov":
        dst = MOV_DSTS[args[0].lower()]
        src = args[1].replace(" ", "").lower()
        mop = 0
        m = re.fullmatch(r"([xy])\+(\w+)", src)
        if m:
            # mov x, x + src: add (op 3 with destination X or Y)
            if m.group(1) != args[0].lower():
                raise AsmError("add form is 'mov x, x + src' or 'mov y, y + src'")
            return OP_MOV, (dst << 5) | (3 << 3) | SOURCES[m.group(2)]
        if args[0].lower() == "crc" and src == "crcswap":
            # v5 S2: exchange the CRC's halves V and H (op 3; source ignored, 4 emitted)
            return OP_MOV, (dst << 5) | (3 << 3) | SOURCES["crc"]
        if src.endswith("late"):
            # half a clock late (pins only): no ~ or :: with it
            if args[0].lower() != "pins":
                raise AsmError("'late' only applies to mov pins")
            return OP_MOV, (dst << 5) | (3 << 3) | SOURCES[src[:-4]]
        if src.startswith("::"):
            mop, src = 2, src[2:]
        elif src[:1] in ("~", "!"):
            mop, src = 1, src[1:]
        return OP_MOV, (dst << 5) | (mop << 3) | SOURCES[src]

    if mnem in ("set", "clr"):
        if args[0].lower() == "flag":
            idx = _num(args[1], defines)
            if not 0 <= idx < 8:
                raise AsmError("flag index must be 0-7")
            return OP_SET, (3 << 5) | ((mnem == "clr") << 4) | idx
        if mnem == "clr":
            raise AsmError("clr only applies to flags")
        imm = _num(args[1], defines)
        if not 0 <= imm < 32:
            raise AsmError("set value must be 0-31")
        return OP_SET, (SET_DSTS[args[0].lower()] << 5) | imm

    raise AsmError(f"unknown instruction '{mnem}'")


_JMP_NAMES = {v: k for k, v in JMP_CONDS.items()}
_WAIT_NAMES = {v: k for k, v in WAIT_SRCS.items()}
_SRC_NAMES = {v: k for k, v in SOURCES.items()}
_OUT_NAMES = {v: k for k, v in OUT_DSTS.items()}
_MOV_NAMES = {v: k for k, v in MOV_DSTS.items()}
_SET_NAMES = {v: k for k, v in SET_DSTS.items()}


def disassemble(word, side_count=0):
    """One instruction word back to source text (canonical form).

    Encodings with no canonical spelling (reserved opcode or fields) come
    back as ".word 0x....", so disassemble -> assemble always round-trips.
    """
    word &= 0xFFFF
    op, sd = word >> 13, (word >> 8) & 31
    side = sd >> (5 - side_count) if side_count else None
    delay = sd & ((1 << (5 - side_count)) - 1)
    raw = f".word {word:#06x}"
    n = (word & 15) or 16
    if op in (OP_JMP, OP_JMP_HI):
        cond = _JMP_NAMES[(word >> 5) & 7]
        text = f"jmp {cond + ', ' if cond else ''}{(word & 31) | (32 if op == OP_JMP_HI else 0)}"
    elif op == OP_WAIT:
        src = (word >> 5) & 3
        text = f"wait {(word >> 7) & 1} {_WAIT_NAMES[src]} {word & 15}"
        if src == 2 and word & 8:
            return raw  # flag index uses 3 bits
        if src == 3 and word & 8:
            if word & 128:
                return raw  # any edge ignores the polarity bit
            text = f"wait any edge {word & 7}"
        elif src == 3:
            text = f"wait {(word >> 7) & 1} edge {word & 7}"
        if word & 16:
            text += " timeout"
    elif op == OP_IN:
        if word & 16:
            return raw
        text = f"in {_SRC_NAMES[(word >> 5) & 7]}, {n}"
    elif op == OP_OUT:
        if word & 16 or (word >> 5) & 7 == 7:
            return raw
        text = f"out {_OUT_NAMES[(word >> 5) & 7]}, {n}"
    elif op == OP_PUSHPULL:
        if word & 16:  # v5 stage 3: the MAC
            idx, r = word & 15, (word >> 5) & 3
            if word & 128:
                q = {v: k for k, v in MAC_RESULTS.items()}.get(idx, idx)
                text = f"mget {[k for k, v in MGET_DSTS.items() if v == r][0]}, " + (f"mac.{q}" if isinstance(q, str) else str(q))
            else:
                c = {v: k for k, v in MAC_CMDS.items()}.get(idx, idx)
                text = "mput " + (f"mac.{c}" if isinstance(c, str) else str(c)) + f", {[k for k, v in MPUT_SRCS.items() if v == r][0]}"
            if side is not None:
                text += f" side {side}"
            if delay:
                text += f" [{delay}]"
            return text
        if word & 31:
            return raw
        is_pull, cond, block = (word >> 7) & 1, (word >> 6) & 1, (word >> 5) & 1
        text = "pull" if is_pull else "push"
        if cond:
            text += " ifempty" if is_pull else " iffull"
        text += " block" if block else " noblock"
    elif op == OP_MOV:
        mop = (word >> 3) & 3
        if mop == 3:
            dst = (word >> 5) & 7
            if dst == 0:
                text = f"mov pins, {_SRC_NAMES[word & 7]} late"
            elif dst in (1, 2):
                r = _MOV_NAMES[dst]
                text = f"mov {r}, {r} + {_SRC_NAMES[word & 7]}"
            elif dst == 3 and word & 7 == 4:
                text = "mov crc, crc swap"
            else:
                return raw
        else:
            prefix = ["", "~", "::"][mop]
            text = f"mov {_MOV_NAMES[(word >> 5) & 7]}, {prefix}{_SRC_NAMES[word & 7]}"
    elif op == OP_SET:
        dst, imm = (word >> 5) & 7, word & 31
        if dst == 3:
            if imm & 8:
                return raw
            text = f"{'clr' if imm & 16 else 'set'} flag, {imm & 7}"
        elif dst in _SET_NAMES:
            text = f"set {_SET_NAMES[dst]}, {imm}"
        elif dst in (SET_SKIP, SET_WAKE):
            text = f"{'skip' if dst == SET_SKIP else 'wake'} {cond_name(imm)}"
        elif dst == SET_PAGE and imm < 8:
            text = f"page {imm}"
        else:
            return raw
    else:
        return raw
    if side is not None:
        text += f" side {side}"
    if delay:
        text += f" [{delay}]"
    return text


def assemble_file(path):
    with open(path) as f:
        return assemble(f.read())


def edge_timing(program, config):
    """Analyze a Program with the same EngineConfig used to load it."""
    from .edgetime import TimingReport

    return TimingReport(program, config)


def main(argv=None):
    import argparse
    import json

    ap = argparse.ArgumentParser(description="PEMU assembler")
    ap.add_argument("source")
    ap.add_argument("-o", "--output", help="write hex words, one per line")
    ap.add_argument("--edge-timing", action="store_true", help="print the permitted pad edge report")
    ap.add_argument("--config", metavar="CONFIG.json", help="EngineConfig fields for the timing report")
    ap.add_argument("--check", metavar="SPEC.json", help="check timing constraints and print the report")
    args = ap.parse_args(argv)
    timing = args.edge_timing or args.config or args.check
    failed = False
    try:
        prog = assemble_file(args.source)
        if timing:
            from .host import EngineConfig

            settings = {}
            if args.config:
                with open(args.config) as f:
                    settings = json.load(f)
                if not isinstance(settings, dict):
                    raise ValueError("timing config must be a JSON object")
            report = edge_timing(prog, EngineConfig(**settings))
            checks = []
            if args.check:
                with open(args.check) as f:
                    checks = report.check(json.load(f))
            print(report.render())
            for passed, message in checks:
                print(f"{'PASS' if passed else 'FAIL'} {message}")
                failed |= not passed
    except (AsmError, OSError, TypeError, ValueError) as exc:
        print(f"{args.source}: {exc}", file=sys.stderr)
        return 1
    text = "".join(f"{w:04x}\n" for w in prog.code)
    if args.output:
        with open(args.output, "w") as f:
            f.write(text)
    elif not timing:
        sys.stdout.write(text)
    print(
        f"; {prog.name}: {len(prog)} words, wrap {prog.wrap_bottom}..{prog.wrap_top}, "
        f"side_set {prog.side_count}{' pindirs' if prog.side_pindir else ''}, trap {prog.trap}",
        file=sys.stderr,
    )
    return int(failed)


if __name__ == "__main__":
    if not __package__:
        # Support the same timing options when invoked directly from a checkout.
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        __package__ = "pemu"
    sys.exit(main())
