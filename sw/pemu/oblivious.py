"""A syntactic check, independent of the timing pass: no decision reads data.

`data_decisions(prog, cfg)` returns the instructions whose control decision
can read data (an empty list means none). It shares no code with
`pemu.timing`; it backs that tool's verdict on the shipped programs with an
argument short enough to check by hand (docs/timing-soundness.md,
"An independent check"):

1. Taint. A register is *tainted* if some instruction anywhere in the
   program can write it from data. Data is the TX FIFO words (so OSR is
   always tainted), the input pins (`in pins`, `mov pins`, `jmp pin`,
   `skip/wake pin`), TIME and MAC results; a `mov`, `in`, `out` or CRC feed
   taints its destination if its source is tainted. This is a fixpoint over
   the whole program, ignoring order, so it over-approximates every path.
2. Decisions. A `jmp` on X or Y, `jmp pin`, a `skip`/`wake` on X, Y or the
   pin, `out pc`, `mov pc` and an `mput` whose value sets the MAC's busy
   time are decisions on their operands. Waits, FIFO accesses, flags and the
   OSR/ISR bit counts are not data (the counts move by fixed amounts).
3. Pin feedback. A `wait` on a pin (`pin`, `gpio`, `edge`) is a decision
   on that pin's level. The level is the environment's, the same in both
   runs, unless the program itself writes that pin with data: an `out` to
   pins or pindirs (always OSR data), or a `mov` to pins or pindirs from a
   tainted source. Then the pad reads its own output back (an open-drain
   bus reads back the direction, after its rise time; LOOPBACK feeds every
   output back), so the wait is a decision on data. Without the pin map
   (cfg.in_base, cfg.out_base, cfg.out_count, cfg.diff left None) every
   pin may be every other pin. `jmp pin`, `skip pin` and `wake pin` are
   decisions on data already (rule 2). The line decoder is a path inside
   the chip: with LINECFG.EN (cfg.line_en; unknown counts as on) the
   engine's pins 12-14 are decoded from RX_PIN (and RX_PIN + 1 with SE0),
   so a wait on 12-14 also reads those pins (cfg.rx_pin; unknown: any pin).
4. Claim. If no decision reads a tainted register or a data-written pin,
   then by induction on ticks two runs that differ only in data have the
   same PC, delay, skip, wake, page, bit counts, untainted registers, FIFO
   levels and flags on every tick (in the same environment), so they
   evaluate the same instruction on every tick and write the same pin
   groups. A constant write (SET, side-set, `mov` from an untainted
   register) then happens on the same tick with the same value in both, so
   the pins it drives read back the same. That step needs the "no data
   decision" premise: where data decides whether or which constant is
   written, the read-back differs, and rule 2 has already rejected the
   program.
"""

from .asm import OP_IN, OP_JMP, OP_JMP_HI, OP_MOV, OP_OUT, OP_PUSHPULL, OP_SET, OP_WAIT

X, Y, CRC, ISR, OSR = "x", "y", "crc", "isr", "osr"
DATA = "data"                                    # pins, TIME, MAC results
MOV_SRC = {0: DATA, 1: X, 2: Y, 3: None, 4: CRC, 5: DATA, 6: ISR, 7: OSR}
IN_SRC = MOV_SRC


def taint(prog, cfg):
    """The registers some instruction can write from data."""
    t = {OSR, DATA}
    changed = True
    while changed:
        changed = False
        for w in prog.code:
            op, dst, src = w >> 13, (w >> 5) & 7, w & 7
            n = (w & 15) or 16
            new = set()
            if op == OP_IN:                      # IN's source is bits 7:5 (docs/isa.md)
                if IN_SRC[dst] in t:
                    new.add(ISR)
                    if cfg.crc_in and n == 1:
                        new.add(CRC)
            elif op == OP_OUT:                   # from OSR: always tainted
                new |= {1: {X}, 2: {Y}, 6: {ISR}}.get(dst, set())
                if cfg.crc_out and n == 1:
                    new.add(CRC)
            elif op == OP_PUSHPULL and w & 16 and w & 128:    # mget
                new.add([X, Y, ISR, OSR][(w >> 5) & 3])
            elif op == OP_MOV:
                d = {1: X, 2: Y, 3: CRC, 6: ISR, 7: OSR}.get(dst)
                mop = (w >> 3) & 3
                srcs = {MOV_SRC[src]}
                if mop == 3 and d in (X, Y):
                    srcs.add(d)                  # add
                if mop == 3 and d == CRC:
                    srcs = {CRC}                 # swap V and H: H is fed with V's data
                if d and srcs & t:
                    new.add(d)
            if not new <= t:
                t |= new
                changed = True
    return t


def fed_back(prog, cfg, t):
    """{pin: word index} for the pins some instruction writes with data."""
    ob = getattr(cfg, "out_base", None)
    out = {}
    for pc, w in enumerate(prog.code):
        op, f = w >> 13, (w >> 5) & 7
        if op == OP_OUT and f in (0, 4):
            n = (w & 15) or 16
        elif op == OP_MOV and f in (0, 4) and MOV_SRC[w & 7] in t:
            n = getattr(cfg, "out_count", None) or 16
        else:
            continue
        if ob is None:
            pins = range(16)
        else:
            pins = [(ob + i) % 16 for i in range(n)]
            if getattr(cfg, "diff", None) is not False:
                pins.append((ob + 1) % 16)
        for p in pins:
            out.setdefault(p, pc)
    return out


def data_decisions(prog, cfg):
    """[(word index, text)] for every decision that can read data."""
    t = taint(prog, cfg)
    out = []
    fed = fed_back(prog, cfg, t)
    ib = getattr(cfg, "in_base", None)
    line_en, rx = getattr(cfg, "line_en", None), getattr(cfg, "rx_pin", None)

    def bad(pc, why):
        out.append((pc, f"`{prog.lines[pc][1]}` (line {prog.lines[pc][0]}): {why}"))

    for pc, w in enumerate(prog.code):
        op, f = w >> 13, (w >> 5) & 7
        if op in (OP_JMP, OP_JMP_HI):
            reads = {1: {X}, 2: {X}, 3: {Y}, 4: {Y}, 5: {X, Y}, 6: {DATA}}.get(f, set())
            if reads & t:
                bad(pc, "a jump on data")
        elif op == OP_SET and f in (5, 6):       # wake, skip
            sel = w & 15
            reads = {0: {X, Y}, 1: {X, Y}, 2: {X}, 3: {X}, 6: {DATA}}.get(sel, set())
            if reads & t:
                bad(pc, f"a {'skip' if f == 6 else 'wake'} on data")
        elif op == OP_WAIT and f & 3 != 2 and fed:      # pin, gpio or edge, not flag
            src, idx = f & 3, w & 15
            if src == 0:
                reads = [idx]
            elif ib is None:
                reads = range(16)
            else:
                reads = [(ib + (idx if src == 1 else idx & 7)) % 16]
            if line_en is not False and set(reads) & {12, 13, 14}:
                # LINECFG.EN: pins 12-14 are decoded from RX_PIN (and RX_PIN + 1)
                reads = list(reads) + (list(range(16)) if rx is None else [rx, (rx + 1) % 16])
            hit = [p for p in reads if p in fed]
            if hit:
                bad(pc, f"a wait on pin {hit[0]}, which line {prog.lines[fed[hit[0]]][0]} writes with data "
                        f"(the pad reads it back)")
        elif op == OP_OUT and f == 5:
            bad(pc, "`out pc` jumps on data")
        elif op == OP_MOV and f == 5 and MOV_SRC[w & 7] in t:
            bad(pc, "`mov pc` from data")
        elif op == OP_PUSHPULL and w & 16 and not w & 128 and w & 15 in (3, 4, 5, 13):
            if [X, Y, None, ISR][(w >> 5) & 3] in t:   # None: TIME, the same in both runs
                bad(pc, "an `mput` whose value sets the MAC's busy time is data")
    return out
