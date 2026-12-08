"""Symbolic (z3) encoding of one PEMU engine, tick by tick.

This is the part of the superoptimiser that says what a program *does*: the
semantics of docs/isa.md (executable form: sw/pemu/model.py, Engine.execute)
restricted to the instruction subset S and configuration space C below, over
a bounded number of ticks, with every instruction word and every
configuration field allowed to be a solver variable. `check_encoding.py`
checks it against sw/pemu/model.py on random programs (1500 uniform +
targeted ones; numbers in RESULTS.txt).

Instruction subset S (every canonical encoding of these, any delay, any
side-set value, any operand):
    jmp <any of the 8 conditions>, <target inside the program>
    wait 0|1 gpio n / wait 0|1 pin n / wait 0|1 edge n / wait any edge n
        (no flag source, no timeout)
    in <pins|x|y|null|crc|time|isr|osr>, 1..16
    out <pins|x|y|null>, 1..16
    push [iffull] [block|noblock] / pull [ifempty] [block|noblock]
    mov <pins|x|y|crc|isr|osr>, [~|::]<any source>;  mov x|y, x|y + <any source>
    set <pins|x|y>, 0..31; nop (mov y,y); page 0;
    skip <x<y|x==y|xneg|xodd|txdata|rxfull|pin|osre>, either polarity
  Left out (they cannot help the specs searched here, or need state the
  specs do not model): event flags (wait flag, set/clr flag, skip flag n),
  wake, wait timeouts, writes to PC or PINDIRS, out isr, mov pins late.

Configuration space C (all symbolic unless a spec fixes a field):
    OUT_BASE, SET_BASE, SIDE_BASE, IN_BASE, JMP_PIN  0..15
    OUT_COUNT 1..16, SET_COUNT 0..5, SIDE_COUNT 0..3 (SIDE_PINDIR = 0)
    IN_RIGHT, OUT_RIGHT, AUTOPUSH, AUTOPULL, PUSH_THRESH 1..16, PULL_THRESH 1..16
    initial X, Y, CRC (any 16-bit values), WRAP_BOTTOM / WRAP_TOP (inside the
    1..64-word program), TRAP 0..511, ORIGIN 0, CLKDIV 0 (one tick per clock),
    no CRC feed (CRC_IN = CRC_OUT = 0), DIFF = 0.

Environment: one observed output pin P (a dedicated output, pins 8-14), one
input pin Q (the engine-visible level, after the synchronizer; every other
input reads 0), a list of TX FIFO words with the tick each becomes visible,
and an RX FIFO that never fills (the host or a DMA drains it). The program
must keep its PC inside its own k words on every tick (it may not run into
memory it does not own).
"""

import z3

M16 = 0xFFFF


def bv(v, w):
    return z3.BitVecVal(v, w)


def zx(e, w):
    """Zero-extend bit-vector e to width w."""
    return z3.ZeroExt(w - e.size(), e) if e.size() < w else e


def mux(sel, items):
    """items[sel] for a symbolic bit-vector selector (items are z3 terms)."""
    r = items[-1]
    for i in range(len(items) - 2, -1, -1):
        r = z3.If(sel == i, items[i], r)
    return r


def bit(v, i):
    """Bit i (symbolic, any width) of 16-bit v, as a Bool."""
    return z3.Extract(0, 0, z3.LShR(v, zx(i, 16))) == 1


def nfield(v4):
    """4-bit count field (0 means 16) -> 6-bit value 1..16."""
    return z3.If(v4 == 0, bv(16, 6), zx(v4, 6))


def mask_n(n6):
    """(1 << n) - 1 as 16 bits, for n = 1..16."""
    return (bv(1, 16) << zx(n6, 16)) - 1


def bitrev(v):
    return z3.Concat(*[z3.Extract(i, i, v) for i in range(16)])


CFG_FIELDS = {
    # name: (width or 'bool', constraint builder)
    "out_base": 4, "set_base": 4, "side_base": 4, "in_base": 4, "jmp_pin": 4,
    "out_count": 6, "set_count": 3, "side_count": 2,
    "in_right": "bool", "out_right": "bool", "autopush": "bool", "autopull": "bool",
    "push_thresh": 6, "pull_thresh": 6,
    "x": 16, "y": 16, "crc": 16, "wrap_bottom": 6, "wrap_top": 6, "trap": 9,
}


class Config:
    """Engine configuration: each field a z3 variable, or fixed by the spec."""

    def __init__(self, k, fixed=None, prefix="cfg"):
        if not 1 <= k <= 64:
            raise ValueError("the superoptimizer searches one 64-word page")
        fixed = fixed or {}
        # Complete configurations saved before the pipeline use reset TRAP.
        # A synthesis query with only a few fixed fields can choose its TRAP.
        if "trap" not in fixed and CFG_FIELDS.keys() - {"trap"} <= fixed.keys():
            fixed = dict(fixed, trap=0)
        self.k = k
        self.v = {}
        self.cons = []
        for name, w in CFG_FIELDS.items():
            if name in fixed:
                val = fixed[name]
                if w != "bool" and not 0 <= val < (1 << w):
                    raise ValueError(f"{name} does not fit the configured register field")
                self.v[name] = z3.BoolVal(bool(val)) if w == "bool" else bv(val, w)
            elif w == "bool":
                self.v[name] = z3.Bool(f"{prefix}_{name}")
            else:
                self.v[name] = z3.BitVec(f"{prefix}_{name}", w)
        v = self.v
        for f in ("out_count", "push_thresh", "pull_thresh"):
            self.cons += [v[f] >= 1, v[f] <= 16]
        self.cons += [z3.ULE(v["set_count"], 5), z3.ULT(zx(v["wrap_bottom"], 9), k),
                      z3.ULT(zx(v["wrap_top"], 9), k)]

    def __getitem__(self, name):
        return self.v[name]

    def value(self, model):
        out = {}
        for name, w in CFG_FIELDS.items():
            e = model.eval(self.v[name], model_completion=True)
            out[name] = z3.is_true(e) if w == "bool" else e.as_long()
        return out


def word_in_S(w, k):
    """Constraint: 16-bit word w is a canonical instruction of subset S whose
    jump target (if any) lies inside a k-word program."""
    op = z3.Extract(15, 13, w)
    f75 = z3.Extract(7, 5, w)
    b4 = z3.Extract(4, 4, w)
    lo5 = z3.Extract(4, 0, w)
    jt = zx(lo5, 9)
    is_jmp = z3.And(op == 0, z3.ULT(jt, k))
    is_jmp_hi = z3.And(op == 6, z3.ULT(jt + 32, k)) if k > 32 else z3.BoolVal(False)
    wsrc = z3.Extract(6, 5, w)
    widx = z3.Extract(3, 0, w)
    is_wait = z3.And(op == 1, b4 == 0, wsrc != 2,
                     # any edge (src 3, idx[3]) ignores the polarity: canonical pol 0
                     z3.Implies(z3.And(wsrc == 3, z3.Extract(3, 3, widx) == 1),
                                z3.Extract(7, 7, w) == 0))
    is_in = z3.And(op == 2, b4 == 0)
    is_out = z3.And(op == 3, b4 == 0, z3.ULE(f75, 3))
    is_pp = z3.And(op == 4, lo5 == 0)
    mop = z3.Extract(4, 3, w)
    is_mov = z3.And(op == 5, f75 != 4, f75 != 5,
                    z3.Implies(mop == 3, z3.Or(f75 == 1, f75 == 2)))
    cond_ok = z3.Extract(3, 3, w) == 0          # no flag conditions
    is_set = z3.And(op == 7, z3.Or(f75 == 0, f75 == 1, f75 == 2, f75 == 7,
                                   z3.And(f75 == 6, cond_ok)))
    # Only PAGE 0 is in S. An annulled PAGE also prefixes the next direct JMP.
    is_set = z3.And(is_set, z3.Implies(f75 == 7, lo5 == 0))
    return z3.Or(is_jmp, is_jmp_hi, is_wait, is_in, is_out, is_pp, is_mov, is_set)


class Env:
    """One test environment: input pin waveform, TX FIFO words, start level."""

    def __init__(self, ticks, q=None, tx=(), line0=0, time0=0):
        self.T = ticks
        self.q = list(q) if q is not None else [0] * ticks   # engine-visible level of Q
        assert len(self.q) >= ticks
        self.tx = list(tx)      # [(tick it becomes visible, 16-bit word)]
        self.line0 = line0
        # TIME at tick 0. Real runs start at 0 (restart clears TIME); the
        # bounded proofs also use an arbitrary symbolic value, so that a
        # program cannot rely on TIME being small in a short window.
        self.time0 = time0


class Trace:
    def __init__(self):
        self.line = []      # Bool per tick: level of P after the tick
        self.push = []      # (Bool, bv16) per tick: an RX push and its word
        self.valid = []     # Bool per tick: PC is inside the program
        self.stray = []     # Bool per tick: a pin other than P is written
        self.pwrite = []    # Bool per tick: pin P is written
        self.pc = []


def run(words, cfg, env, P=8, Q=8):
    """Unroll the engine for env.T ticks. words: list of z3 bv16 (k words)."""
    k = len(words)
    T = env.T
    c = cfg
    pc = bv(0, 9)
    delay = bv(0, 5)
    page_prefix = z3.BoolVal(False)
    wrap_top, wrap_bottom = zx(c["wrap_top"], 9), zx(c["wrap_bottom"], 9)
    x, y, crc = c["x"], c["y"], c["crc"]
    isr, icnt = bv(0, 16), bv(0, 6)
    osr, ocnt = bv(0, 16), bv(16, 6)
    armed, elvl, annul = z3.BoolVal(False), z3.BoolVal(False), z3.BoolVal(False)
    head = bv(0, 4)
    line = z3.BoolVal(bool(env.line0))
    sc = c["side_count"]
    sc5 = zx(sc, 5)
    tr = Trace()
    ntx = len(env.tx)
    assert ntx <= 15

    # Per-configuration terms, built once (not per tick): which bit of a
    # write lands on pin P, as an index and a one-hot mask, per base field;
    # and where input pin Q lands in the IN_BASE-rotated pin word.
    wb = {}
    for f in ("out_base", "set_base", "side_base"):
        idx = bv(P, 4) - c[f]
        wb[f] = (zx(idx, 6), bv(1, 16) << zx(idx, 16))
    q_rel = bv(1, 16) << zx(bv(Q, 4) - c["in_base"], 16)
    jmp_is_q = c["jmp_pin"] == Q
    in_base = c["in_base"]

    def write_hit(base, n6, val16):
        """(hit, level) of pin P for an n-bit write of val16 at base field."""
        idx6, onehot = wb[base]
        return z3.ULT(idx6, n6), (val16 & onehot) != 0

    for t in range(T):
        qt = env.q[t]
        qb = qt if z3.is_expr(qt) else z3.BoolVal(bool(qt & 1))   # level of Q

        def pinbit(idx4):   # absolute input pin idx4 (only Q can be 1)
            return z3.And(qb, idx4 == Q)
        vis = sum(1 for (a, _) in env.tx if a <= t)
        avail = z3.ULT(zx(head, 5), bv(vis, 5)) if vis else z3.BoolVal(False)
        front = mux(head, [wd if z3.is_expr(wd) else bv(wd & M16, 16)
                           for (_, wd) in env.tx] + [bv(0, 16)]) \
            if ntx else bv(0, 16)
        tr.valid.append(z3.ULT(pc, k))
        tr.pc.append(pc)
        ev = delay == 0                       # this tick evaluates an instruction
        ins = mux(pc, words) if k > 1 else words[0]
        op = z3.Extract(15, 13, ins)
        sd = z3.Extract(12, 8, ins)
        dmask = z3.LShR(bv(31, 5), sc5)
        dly = sd & dmask
        side_val = z3.LShR(sd, bv(5, 5) - sc5)
        f75 = z3.Extract(7, 5, ins)
        lo4 = z3.Extract(3, 0, ins)
        n = nfield(lo4)
        cancelled = annul

        rel_in = z3.If(qb, q_rel, bv(0, 16))
        now = env.time0 + t if z3.is_expr(env.time0) else bv((env.time0 + t) & M16, 16)
        sources = [rel_in, x, y, bv(0, 16), crc, now, isr, osr]
        src3 = f75   # IN source
        osre = z3.UGE(ocnt, c["pull_thresh"])

        def cond(code5):
            sel = z3.Extract(3, 0, code5)
            neg = z3.Extract(4, 4, code5) == 1
            r = mux(sel, [z3.ULT(x, y), x == y, z3.Extract(15, 15, x) == 1,
                          z3.Extract(0, 0, x) == 1, avail, z3.BoolVal(False),
                          z3.And(qb, jmp_is_q), osre])
            return z3.Xor(r, neg)

        is_op = [z3.And(z3.Not(cancelled), op == i) for i in range(8)]
        is_jmp = z3.Or(is_op[0], is_op[6])

        # ---- JMP
        jc = f75
        take = mux(jc, [z3.BoolVal(True), x == 0, x != 0, y == 0, y != 0, x != y,
                        z3.And(qb, jmp_is_q), z3.Not(osre)])
        jtarget = zx(z3.Concat(z3.If(op == 6, bv(1, 1), bv(0, 1)), z3.Extract(4, 0, ins)), 9)
        jmp_x = z3.If(jc == 2, x - 1, x)
        jmp_y = z3.If(jc == 4, y - 1, y)

        # ---- WAIT
        pol = z3.Extract(7, 7, ins) == 1
        wsrc = z3.Extract(6, 5, ins)
        p_gpio = pinbit(lo4)
        p_rel = pinbit(in_base + lo4)
        p_edge = pinbit(in_base + (lo4 & 7))
        anyedge = z3.Extract(3, 3, ins) == 1
        w_done_any = z3.And(armed, p_edge != elvl)
        w_done_edge = z3.And(armed, p_edge == pol)
        w_done = mux(wsrc, [p_gpio == pol, p_rel == pol, z3.BoolVal(False),
                            z3.If(anyedge, w_done_any, w_done_edge)])
        w_armed = z3.If(wsrc == 3,
                        z3.If(anyedge, z3.BoolVal(True),
                              z3.Or(armed, z3.And(z3.Not(w_done_edge), p_edge != pol))),
                        armed)
        w_elvl = z3.If(z3.And(wsrc == 3, anyedge, z3.Not(armed)), p_edge, elvl)

        # ---- IN
        data_in = mux(src3, sources) & mask_n(n)
        nisr = z3.If(c["in_right"],
                     z3.LShR(isr, zx(n, 16)) | (data_in << (bv(16, 16) - zx(n, 16))),
                     (isr << zx(n, 16)) | data_in)
        ncnt = z3.If(z3.UGE(icnt + n, 16), bv(16, 6), icnt + n)
        in_push = z3.And(c["autopush"], z3.UGE(ncnt, c["push_thresh"]))

        # ---- OUT
        need_pull = z3.And(c["autopull"], osre)
        out_ok = z3.Or(z3.Not(need_pull), avail)
        osrc = z3.If(need_pull, front, osr)
        obase = z3.If(need_pull, bv(0, 6), ocnt)
        out_data = z3.If(c["out_right"], osrc & mask_n(n),
                         z3.LShR(osrc, bv(16, 16) - zx(n, 16)))
        out_osr = z3.If(c["out_right"], z3.LShR(osrc, zx(n, 16)), osrc << zx(n, 16))
        out_cnt = z3.If(z3.UGE(obase + n, 16), bv(16, 6), obase + n)

        # ---- PUSH / PULL
        is_pull = z3.Extract(7, 7, ins) == 1
        ppcond = z3.Extract(6, 6, ins) == 1
        block = z3.Extract(5, 5, ins) == 1
        push_noop = z3.And(ppcond, z3.ULT(icnt, c["push_thresh"]))
        pull_noop = z3.And(ppcond, z3.ULT(ocnt, c["pull_thresh"]))
        pull_stall = z3.And(z3.Not(pull_noop), z3.Not(avail), block)
        pull_fifo = z3.And(z3.Not(pull_noop), avail)
        pull_x = z3.And(z3.Not(pull_noop), z3.Not(avail), z3.Not(block))

        # ---- MOV
        mop = z3.Extract(4, 3, ins)
        msrc = mux(z3.Extract(2, 0, ins), sources)
        mval = z3.If(mop == 1, ~msrc, z3.If(mop == 2, bitrev(msrc), msrc))
        madd = mop == 3

        # ---- SET
        imm = z3.Extract(4, 0, ins)
        imm16 = zx(imm, 16)

        # ---- completion
        done = z3.Or(cancelled,
                     z3.Not(z3.Or(z3.And(is_op[1], z3.Not(w_done)),
                                  z3.And(is_op[3], z3.Not(out_ok)),
                                  z3.And(is_op[4], is_pull, pull_stall))))

        # ---- registers (only completed, non-cancelled instructions change them)
        is_in, is_out, is_pp, is_mov, is_set = is_op[2], is_op[3], is_op[4], is_op[5], is_op[7]
        nx = x
        nx = z3.If(is_jmp, jmp_x, nx)
        nx = z3.If(z3.And(is_out, out_ok, f75 == 1), zx(out_data, 16), nx)
        nx = z3.If(z3.And(is_mov, f75 == 1), z3.If(madd, x + msrc, mval), nx)
        nx = z3.If(z3.And(is_set, f75 == 1), imm16, nx)
        ny = y
        ny = z3.If(is_jmp, jmp_y, ny)
        ny = z3.If(z3.And(is_out, out_ok, f75 == 2), out_data, ny)
        ny = z3.If(z3.And(is_mov, f75 == 2), z3.If(madd, y + msrc, mval), ny)
        ny = z3.If(z3.And(is_set, f75 == 2), imm16, ny)
        ncrc = z3.If(z3.And(is_mov, f75 == 3), mval, crc)

        push_now = z3.Or(z3.And(is_in, in_push),
                         z3.And(is_pp, z3.Not(is_pull), z3.Not(push_noop)))
        push_val = z3.If(is_in, nisr, isr)
        nisr2 = z3.If(push_now, bv(0, 16),
                      z3.If(is_in, nisr, z3.If(z3.And(is_mov, f75 == 6), mval, isr)))
        nicnt = z3.If(push_now, bv(0, 6),
                      z3.If(is_in, ncnt, z3.If(z3.And(is_mov, f75 == 6), bv(0, 6), icnt)))

        pop = z3.Or(z3.And(is_out, out_ok, need_pull),
                    z3.And(is_pp, is_pull, pull_fifo))
        nosr = osr
        nocnt = ocnt
        nosr = z3.If(z3.And(is_out, out_ok), out_osr, nosr)
        nocnt = z3.If(z3.And(is_out, out_ok), out_cnt, nocnt)
        nosr = z3.If(z3.And(is_pp, is_pull, pull_fifo), front,
                     z3.If(z3.And(is_pp, is_pull, pull_x), x, nosr))
        nocnt = z3.If(z3.And(is_pp, is_pull, z3.Or(pull_fifo, pull_x)), bv(0, 6), nocnt)
        nosr = z3.If(z3.And(is_mov, f75 == 7), mval, nosr)
        nocnt = z3.If(z3.And(is_mov, f75 == 7), bv(0, 6), nocnt)

        # ---- pin P: the instruction's own write, then side-set on top
        h_out, l_out = write_hit("out_base", n, zx(out_data, 16))
        h_mov, l_mov = write_hit("out_base", c["out_count"], mval)
        h_set, l_set = write_hit("set_base", zx(c["set_count"], 6), imm16)
        h_side, l_side = write_hit("side_base", zx(sc, 6), zx(side_val, 16))
        wr = z3.Or(z3.And(is_out, out_ok, f75 == 0, h_out),
                   z3.And(is_mov, f75 == 0, h_mov),
                   z3.And(is_set, f75 == 0, h_set))
        lv = z3.If(is_out, l_out, z3.If(is_mov, l_mov, l_set))
        nline = z3.If(wr, lv, line)
        nline = z3.If(z3.And(sc != 0, h_side), l_side, nline)

        skip_now = z3.And(is_set, f75 == 6, cond(imm))
        npc_seq = z3.If(pc == wrap_top, wrap_bottom, pc + 1)
        jump = z3.And(is_jmp, take)
        npc = z3.If(done, z3.If(jump, jtarget, npc_seq), pc)
        # CLKDIV 0 reserves a tick for the fetch on all outcomes of the
        # opcode, including a false predicate and a SKIP-cancelled JMP.
        resident = z3.Or(jtarget == pc, jtarget == npc_seq, jtarget == wrap_bottom,
                         jtarget == c["trap"])
        refill = z3.And(z3.Or(op == 0, op == 6), z3.Or(page_prefix, z3.Not(resident)))
        retire_delay = z3.If(z3.And(refill, dly == 0), bv(1, 5), dly)

        # ---- commit (an evaluated tick) or count down the delay
        ev_done = z3.And(ev, done)
        tr.line.append(z3.If(ev, nline, line))
        tr.push.append((z3.And(ev, push_now), push_val))

        def other(base, n6):   # an n-bit write at base touches a pin other than P
            return z3.Or(z3.UGE(n6, 2), z3.And(n6 == 1, base != P))
        w_out = z3.And(is_out, out_ok, f75 == 0)
        w_mov = z3.And(is_mov, f75 == 0)
        w_set = z3.And(is_set, f75 == 0)
        w_side = sc != 0
        tr.stray.append(z3.And(ev, z3.Or(
            z3.And(w_out, other(c["out_base"], n)),
            z3.And(w_mov, other(c["out_base"], c["out_count"])),
            z3.And(w_set, other(c["set_base"], zx(c["set_count"], 6))),
            z3.And(w_side, other(c["side_base"], zx(sc, 6))))))
        tr.pwrite.append(z3.And(ev, z3.Or(z3.And(w_out, h_out), z3.And(w_mov, h_mov),
                                          z3.And(w_set, h_set), z3.And(w_side, h_side))))
        pc = z3.If(ev, npc, pc)
        delay = z3.If(ev, z3.If(done, retire_delay, bv(0, 5)), delay - 1)
        page_prefix = z3.If(ev_done, z3.And(op == 7, f75 == 7), page_prefix)
        x = z3.If(ev_done, nx, x)
        y = z3.If(ev_done, ny, y)
        crc = z3.If(ev_done, ncrc, crc)
        isr = z3.If(ev_done, nisr2, isr)
        icnt = z3.If(ev_done, nicnt, icnt)
        osr = z3.If(ev_done, nosr, osr)
        ocnt = z3.If(ev_done, nocnt, ocnt)
        head = z3.If(z3.And(ev_done, pop), head + 1, head)
        is_wait = is_op[1]
        armed = z3.If(ev, z3.If(done, z3.BoolVal(False), z3.If(is_wait, w_armed, armed)), armed)
        elvl = z3.If(z3.And(ev, z3.Not(done), is_wait), w_elvl, elvl)
        annul = z3.If(ev, z3.And(done, skip_now), annul)
        line = tr.line[-1]
    tr.valid.append(z3.ULT(pc, k))
    tr.final_head = head
    return tr
