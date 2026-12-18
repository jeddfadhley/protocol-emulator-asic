"""The board test's in-fabric player and recorder (fpga/basys3/pemu_basys3_rec.v):
the program format, a reference model of each, and the host protocol.

Player program: 36-bit entries, played from the clock reset is released
(chip clock 0):

    op [35:34]  0 CHANGE  [33:16] dt, [15:0] value: the chip's inputs
                          (ui_in << 8 | uio_in) become `value` dt clocks after
                          the previous change (the first entry: dt 0, at clock 0)
                1 REPEAT  [33:16] R, [15:0] L: play the L entries just before
                          this one R more times (they may hold REPEATs whose
                          bodies lie inside; at most LOOP_DEPTH nested)
                2 BYTE    [33:16] dt, [7:0] b, [8] FIRST, [9] LAST: dt clocks
                          after the previous entry, an SPI byte as PinBench's
                          host shifts it (mode 0, SCK = clk / 8). From the
                          entry's clock: with FIRST, CS_N low, then HALF
                          clocks later the bits; bit i (MSB first) puts SCK
                          low and MOSI = the bit at +8i, SCK high at +8i+4;
                          with LAST, 64 clocks after the bits began SCK low,
                          and HALF clocks later CS_N high. Only the host pins
                          move.
                3 END
A CHANGE sets all 16 inputs (it wins over a BYTE step on the same clock).
During reset the inputs are RESET_IN16 (CS_N high, uio 0xFF, ui_in[7] = 0:
no strap).

Recorder: each clock t = 0 .. T-1 it forms S = in16 << 24 | out24 (40 bits;
in16 as the chip sampled it at edge t, out24 after edge t). A clock where
(S ^ S_prev) & MASK != 0 (and clock 0) is an "event"; events numbered SKIP ..
SKIP + DEPTH - 1 are stored as t << 40 | S (72 bits). It also counts every
event and keeps two CRC-32s (zlib's) over every clock: of the bytes
ui_in, uio_in and of uo_out, uio_out, uio_oe.
"""

import bisect
import zlib

M16 = 0xFFFF
OP_CHANGE, OP_REPEAT, OP_BYTE, OP_END = 0, 1, 2, 3
HALF = 4
BYTE_CLOCKS = 16 * HALF
SCK, MOSI = 13, 14          # in16 bits of ui_in[5], ui_in[6]
CS = 12
DT_MAX = (1 << 18) - 1
LOOP_DEPTH = 2
OUT_MASK = (1 << 24) - 1          # default: every output bit (uo_out incl. MISO, uio_out, uio_oe)
ALL_MASK = (1 << 40) - 1
RESET_IN16 = 0x10FF


def change(dt, v):
    return OP_CHANGE << 34 | (dt & DT_MAX) << 16 | (v & M16)


def repeat(r, n):
    return OP_REPEAT << 34 | (r & DT_MAX) << 16 | (n & M16)


FIRST, LAST = 0x100, 0x200


def byte(dt, b):
    return OP_BYTE << 34 | (dt & DT_MAX) << 16 | (b & 0x3FF)


END = OP_END << 34


# ------------------------------------------------------------------ encoder

HOST = (1 << CS) | (1 << SCK) | (1 << MOSI)


def _byte_steps(t, pl):
    """The host-pin steps of one BYTE entry: [(time, {bit: level})]."""
    b, first, last = pl & 0xFF, pl & FIRST, pl & LAST
    out = []
    t0 = t
    if first:
        out.append((t, {CS: 0}))
        t0 = t + HALF
    for i in range(8):
        bit = b >> (7 - i) & 1
        out.append((t0 + 2 * HALF * i, {SCK: 0, MOSI: bit}))
        out.append((t0 + 2 * HALF * i + HALF, {SCK: 1, MOSI: bit}))
    if last:
        out.append((t0 + BYTE_CLOCKS, {SCK: 0}))
        out.append((t0 + BYTE_CLOCKS + HALF, {CS: 1}))
    return out


def _apply(v, sets):
    for bit, lvl in sets.items():
        v = (v & ~(1 << bit)) | lvl << bit
    return v


def _host_changes(in_t, in_v):
    """Times and values of the host pins (CS_N, SCK, MOSI) where they change."""
    ht, hv = [], []
    for t, v in zip(in_t, in_v):
        h = v & HOST
        if not hv or hv[-1] != h:
            ht.append(t)
            hv.append(h)
    return ht, hv


def _byte_at(ht, hv, t):
    """If the host pins over clocks t .. t+63 are exactly one BYTE's steps
    (CS_N low throughout), the byte, else None."""
    i = bisect.bisect_right(ht, t) - 1
    if i < 0:
        return None
    steps = []
    for k in range(16):
        ts = t + HALF * k
        j = bisect.bisect_right(ht, ts) - 1
        h = hv[j]
        if h >> CS & 1 or (h >> SCK & 1) != (k & 1):
            return None
        if k % 2 and (h >> MOSI & 1) != steps[-1]:
            return None
        if k % 2 == 0:
            steps.append(h >> MOSI & 1)
        # no other host change inside this half step
        j2 = bisect.bisect_right(ht, ts + HALF - 1) - 1
        if j2 != j:
            return None
    return sum(bit << (7 - i) for i, bit in enumerate(steps))


def _host_at(ht, hv, t):
    return hv[bisect.bisect_right(ht, t) - 1] if t >= ht[0] else None


def _span_ok(ht, hv, t0, t1, steps):
    """The host pins over clocks t0 .. t1-1 change exactly as `steps` say
    (applied to the value just before t0)."""
    v = _host_at(ht, hv, t0 - 1)
    if v is None:
        return False
    want = []
    for ts, sets in steps:
        nv = _apply(v, sets)
        if nv != v:
            want.append((ts, nv))
        v = nv
    i = bisect.bisect_left(ht, t0)
    j = bisect.bisect_left(ht, t1)
    return list(zip(ht[i:j], hv[i:j])) == want


def tokens(in_t, in_v):
    """(op, dt, payload) per player entry before loop compression. Each
    host SPI transaction becomes one BYTE per byte (FIRST on the first, LAST
    on the last); any other input change, and a device change on the same
    clock as a host step, stays a CHANGE (full 16-bit value). A BYTE and a
    CHANGE may share a clock (the player keeps them in two queues)."""
    ht, hv = _host_changes(in_t, in_v)
    starts = {}                          # time -> payload
    covered = set()
    for idx in range(1, len(ht)):
        if not (hv[idx - 1] >> CS & 1 and not hv[idx] >> CS & 1):
            continue
        tf = ht[idx]
        # bytes from tf + HALF on
        pos, pls = tf + HALF, []
        while True:
            b = _byte_at(ht, hv, pos)
            if b is None:
                break
            pls.append(b)
            pos += BYTE_CLOCKS
        if not pls:
            continue
        # try FIRST/LAST forms, longest first; fall back to plain bytes
        n = len(pls)
        cand = []
        for first in (True, False):
            for last in (True, False):
                payloads = [p | (FIRST if (first and k == 0) else 0) | (LAST if (last and k == n - 1) else 0)
                            for k, p in enumerate(pls)]
                t_first = tf if first else tf + HALF
                times = [t_first] + [tf + HALF + BYTE_CLOCKS * k for k in range(1, n)]
                steps = []
                for tt, pl in zip(times, payloads):
                    steps += _byte_steps(tt, pl)
                t0 = tf if first else tf + HALF
                t1 = tf + HALF + BYTE_CLOCKS * n + (2 * HALF if last else 0)
                if _span_ok(ht, hv, t0, t1, steps):
                    cand.append((first + last, times, payloads, steps))
        if not cand:
            continue
        _, times, payloads, steps = max(cand, key=lambda c: c[0])
        for tt, pl in zip(times, payloads):
            starts[tt] = pl
        for ts, _ in steps:
            covered.add(ts)
    ev = []   # (time, kind, payload)
    prev = None
    for t, v in zip(in_t, in_v):
        if prev is not None and t in covered and not (v ^ prev) & ~HOST & M16:
            prev = v
            continue
        ev.append((t, 0, v))
        prev = v
    for t0, pl in starts.items():
        ev.append((t0, 1, pl))      # sorts after a CHANGE at the same clock
    ev.sort()
    out, last_t = [], 0
    for t, kind, pl in ev:
        dt = t - last_t
        while dt > DT_MAX:
            out.append((OP_CHANGE, DT_MAX, _value_before(in_t, in_v, last_t + DT_MAX)))
            dt -= DT_MAX
            last_t += DT_MAX
        out.append((OP_BYTE if kind else OP_CHANGE, dt, pl))
        last_t = t
    return out


def _value_before(in_t, in_v, t):
    return in_v[bisect.bisect_right(in_t, t) - 1]


def _compress(toks, max_len, min_cover, inner_ok):
    """Greedy: at each position, the longest-covering run of copies of the
    tokens just before it. A body must be closed (every REPEAT in it has its
    body inside) and contain no token `inner_ok` rejects."""
    out = []
    last = {}
    pos_out = []
    i, n = 0, len(toks)
    while i < n:
        best = None
        tok = toks[i]
        for p in reversed(last.get(tok, [])[-8:]):
            L = i - p
            if L > max_len:
                continue
            if pos_out[p] is None or len(out) - pos_out[p] != L:
                continue
            body = out[-L:]
            if not all(inner_ok(x) for x in body) or not _closed(body):
                continue
            ref = toks[p:i]
            r = 0
            while r < DT_MAX and i + (r + 1) * L <= n and toks[i + r * L:i + (r + 1) * L] == ref:
                r += 1
            if r and L * r >= min_cover and (best is None or L * r > best[0] * best[1]):
                best = (L, r)
        if best:
            L, r = best
            out.append(("R", r, L))
            pos_out.extend([None] * (L * r))
            i += L * r
            continue
        last.setdefault(tok, []).append(i)
        pos_out.append(len(out))
        out.append(tok)
        i += 1
    return out


def _closed(body):
    for j, x in enumerate(body):
        if x[0] == "R" and x[2] > j:
            return False
    return True


def encode(in_t, in_v):
    """Player program (list of 48-bit ints) for the input change lists."""
    toks = tokens(in_t, in_v)
    lvl1 = _compress(toks, 64, 12, lambda x: x[0] != "R")
    lvl2 = _compress(lvl1, 4096, 24, lambda x: not (x[0] == "R" and x[2] > 64))
    prog = []
    for x in lvl2:
        if x[0] == "R":
            prog.append(repeat(x[1], x[2]))
        elif x[0] == OP_BYTE:
            prog.append(byte(x[1], x[2]))
        else:
            prog.append(change(x[1], x[2]))
    prog.append(END)
    return prog


# ------------------------------------------------------------------ player reference

def fetch(prog):
    """The entry stream the fetcher makes (loops unrolled): [(op, dt, payload)],
    with the loop stack as in the HDL (rec_player)."""
    stack = []        # [pc of the REPEAT, remaining]
    pc = 0
    out = []
    while True:
        e = prog[pc]
        op = e >> 34
        if op == OP_END:
            return out
        if op in (OP_CHANGE, OP_BYTE):
            out.append((op, e >> 16 & DT_MAX, e & (M16 if op == OP_CHANGE else 0x3FF)))
            pc += 1
            continue
        r, n = e >> 16 & DT_MAX, e & M16
        if stack and stack[-1][0] == pc:
            stack[-1][1] -= 1
            if stack[-1][1] == 0:
                stack.pop()
                pc += 1
            else:
                pc -= n
        else:
            if len(stack) >= LOOP_DEPTH:
                raise ValueError(f"loops nested deeper than {LOOP_DEPTH} at {pc}")
            if r == 0 or n == 0 or n > pc:
                raise ValueError(f"bad REPEAT at {pc}")
            stack.append([pc, r])
            pc -= n


def play(prog, reset_in=RESET_IN16):
    """What the player puts on the chip's inputs: change lists (times, values)."""
    ev = {}           # time -> list of (prio, op, payload); CHANGE wins (applied last)
    t = 0
    for op, dt, pl in fetch(prog):
        t += dt
        if op == OP_CHANGE:
            ev.setdefault(t, []).append((1, pl))
        else:
            for ts, sets in _byte_steps(t, pl):
                ev.setdefault(ts, []).append((0, sets))
    ts_out, vs_out = [], []
    v = reset_in
    for tm in sorted(ev):
        for prio, pl in sorted(ev[tm], key=lambda x: x[0]):
            v = pl if prio else _apply(v, pl)
        if not vs_out or vs_out[-1] != v:
            ts_out.append(tm)
            vs_out.append(v)
    return ts_out, vs_out


def check_program(prog, in_t, in_v):
    """The player's output must equal the recorded inputs, change for change."""
    pt, pv = play(prog)
    want_t, want_v = list(in_t), list(in_v)
    if (pt, pv) != (want_t, want_v):
        k = next((i for i, x in enumerate(zip(pt, pv, want_t, want_v)) if x[0] != x[2] or x[1] != x[3]),
                 min(len(pt), len(want_t)))
        raise AssertionError(f"player program plays differently at change {k}: "
                             f"{list(zip(pt[k:k + 3], pv[k:k + 3]))} vs {list(zip(want_t[k:k + 3], want_v[k:k + 3]))}")
    return len(want_t)


# ------------------------------------------------------------------ recorder reference

def _value_at(ts, vs, t, j):
    """Value of a change list at time t, with a moving index j."""
    while j + 1 < len(ts) and ts[j + 1] <= t:
        j += 1
    return vs[j], j


def events(in_t, in_v, out_t, out_v, T, mask=OUT_MASK):
    """[(t, S)] the recorder logs over clocks 0..T-1."""
    times = sorted(set(t for t in in_t if t < T) | set(t for t in out_t if t < T) | {0})
    ev, prev = [], None
    ji = jo = 0
    for t in times:
        vi, ji = _value_at(in_t, in_v, t, ji)
        vo, jo = _value_at(out_t, out_v, t, jo)
        s = vi << 24 | vo
        if prev is None or (s ^ prev) & mask:
            ev.append((t, s))
        prev = s
    return ev


def _crc_runs(ts, vs, T, nbytes, crc=0):
    """zlib CRC-32 of the value's bytes (big end first) repeated every clock."""
    for j, t in enumerate(ts):
        if t >= T:
            break
        end = ts[j + 1] if j + 1 < len(ts) and ts[j + 1] < T else T
        n = end - t
        blk = vs[j].to_bytes(nbytes, "big")
        chunk = blk * min(n, 65536)
        while n >= 65536:
            crc = zlib.crc32(chunk, crc)
            n -= 65536
        if n:
            crc = zlib.crc32(blk * n, crc)
    return crc


def crcs(in_t, in_v, out_t, out_v, T):
    return _crc_runs(in_t, in_v, T, 2), _crc_runs(out_t, out_v, T, 3)


# ------------------------------------------------------------------ host protocol
# Every byte the host sends is a lowercase letter or a hex digit (0-9 a-f),
# none of which the bridge (fpga/rtl/uart_spi_bridge.v) takes as a command, so
# both listen on the same UART. The recorder side skips the payload of the
# bridge's 'S' commands. Replies are hex digits and letters too.

def cmd_hex(letter, value, digits):
    return letter.encode() + f"{value:0{digits}x}".encode()


def cmd_load(prog):
    """'z' (pointer to 0) then 'w' + 9 hex digits per entry."""
    return b"z" + b"".join(cmd_hex("w", e, 9) for e in prog)


def cmd_setup(T, mask=OUT_MASK, skip=0, reset_in=RESET_IN16):
    return (cmd_hex("n", T, 8) + cmd_hex("m", mask, 10) + cmd_hex("j", skip, 8)
            + cmd_hex("r", reset_in, 4))


STATUS_FIELDS = (("state", 1), ("flags", 1), ("loaded", 4), ("events", 8), ("stored", 4),
                 ("crc_in", 8), ("crc_out", 8), ("clocks", 8))
STATUS_LEN = sum(n for _, n in STATUS_FIELDS)
DUMP_DIGITS = 18


def parse_status(text):
    """'q' reply: 'q' + hex fields, then 'k'."""
    s = text.decode() if isinstance(text, bytes) else text
    if not (s.startswith("q") and s.endswith("k") and len(s) == STATUS_LEN + 2):
        raise ValueError(f"bad status reply {s!r}")
    out, i = {}, 1
    for name, n in STATUS_FIELDS:
        out[name] = int(s[i:i + n], 16)
        i += n
    out["underrun"] = out["flags"] & 1
    out["full"] = out["flags"] >> 1 & 1
    out["prog_err"] = out["flags"] >> 2 & 1
    return out


def parse_dump(text, n):
    s = text.decode() if isinstance(text, bytes) else text
    if not (s.startswith("d") and s.endswith("k") and len(s) == 2 + n * DUMP_DIGITS):
        raise ValueError(f"bad dump reply ({len(s)} chars for {n} entries)")
    body = s[1:-1]
    out = []
    for i in range(n):
        x = int(body[i * DUMP_DIGITS:(i + 1) * DUMP_DIGITS], 16)
        out.append((x >> 40, x & ((1 << 40) - 1)))
    return out
