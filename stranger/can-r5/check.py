"""My own checker (written from TASK.md and CAN 2.0B as I know it; not the judge).

    python3 stranger/can/check.py MSGS.json TRACE.txt

Decodes uio pin 0 of a run_handin.py trace: finds each SOF, samples every
bit at 75 % (re-synchronising on every recessive-to-dominant edge), removes
stuff bits (and flags a stuff error), parses the base/extended frame,
checks the CRC-15 with an independent bitwise implementation, the fixed
bits, CRC delimiter, ACK delimiter, EOF, and compares with the messages.
Timing: every edge inside a frame must fall on a whole number of 100-clock
bits from the frame's SOF (tolerance given by TOL clocks, default 0),
>= 11 recessive bits before the first SOF, >= 3 bits from the last EOF bit
to the next SOF, no edge after the last frame.
"""
import json
import sys

BIT = 100
TOL = 0


def crc15(bits):
    crc = 0
    for b in bits:
        fb = ((crc >> 14) & 1) ^ b
        crc = (crc << 1) & 0x7FFF
        if fb:
            crc ^= 0x4599
    return crc


def frame_bits(msg):
    """Reference unstuffed bits SOF..CRC for a message (for comparison)."""
    def f(v, n):
        return [(v >> (n - 1 - i)) & 1 for i in range(n)]
    ext, ident, rtr, data = msg["ext"], msg["id"], msg["rtr"], msg["data"]
    b = [0]
    if ext:
        b += f(ident >> 18, 11) + [1, 1] + f(ident & 0x3FFFF, 18) + [rtr, 0, 0]
    else:
        b += f(ident, 11) + [rtr, 0, 0]
    b += f(len(data), 4)
    for d in data:
        b += f(d, 8)
    return b + f(crc15(b), 15)


def load_trace(path):
    ch = []
    for line in open(path):
        t, v = line.split()
        ch.append((int(t), int(v, 16) & 1))
    return ch


def level_at(ch, t):
    lo, hi = 0, len(ch) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if ch[mid][0] <= t:
            lo = mid
        else:
            hi = mid - 1
    return ch[lo][1]


def main():
    items = json.load(open(sys.argv[1]))
    msgs = [it["msg"] for it in items]
    ch = load_trace(sys.argv[2])
    end = ch[-1][0]
    edges = [(t, v) for (t, v) in ch[1:]]       # (clock, new level)
    errs = []
    assert ch[0][1] == 1, "bus not recessive at clock 0"
    pos = 0          # index into edges
    decoded = []
    last_eof_end = None
    while pos < len(edges):
        t, v = edges[pos]
        if v != 0:
            errs.append(f"unexpected rising edge at {t} outside a frame")
            pos += 1
            continue
        sof = t
        if last_eof_end is None:
            if sof < 11 * BIT:
                errs.append(f"first SOF at {sof}, < 11 bits of idle")
        else:
            gap = sof - last_eof_end
            if gap < 3 * BIT - TOL:
                errs.append(f"SOF at {sof} only {gap} clocks after EOF")
        # sample bits; resync on falling edges
        ref = sof        # last resync edge
        k = 0            # bits since ref
        raw = []
        unst = []
        run_v, run_n = None, 0
        stuffing = True
        stage_bits = None
        fields = {}
        t_bit = sof
        frame_edges = []
        while True:
            t_bit = ref + k * BIT
            s = level_at(ch, t_bit + 75)
            raw.append((t_bit, s))
            # resync: look for a falling edge in (t_bit + 75, t_bit + 100 + 75)
            if stuffing:
                if run_n == 5:
                    if s == run_v:
                        errs.append(f"stuff error at {t_bit}")
                        break
                    run_v, run_n = s, 1
                    k += 1
                    continue
                unst.append(s)
                if s == run_v:
                    run_n += 1
                else:
                    run_v, run_n = s, 1
            else:
                unst.append(s)
            n = len(unst)
            # parse progressively
            if n == 14 and "ext" not in fields:
                fields["ext"] = unst[13]
            if "ext" in fields and stage_bits is None:
                if fields["ext"] == 0:
                    hdr = 19
                    dlc = None
                    if n >= hdr:
                        dlc = int("".join(map(str, unst[15:19])), 2)
                        rtr = unst[12]
                        nd = 0 if rtr else min(dlc, 8)
                        stage_bits = hdr + 8 * nd + 15
                else:
                    hdr = 39
                    if n >= hdr:
                        dlc = int("".join(map(str, unst[35:39])), 2)
                        rtr = unst[32]
                        nd = 0 if rtr else min(dlc, 8)
                        stage_bits = hdr + 8 * nd + 15
            if stage_bits is not None and stuffing and n == stage_bits:
                # last CRC bit: a stuff bit may still follow
                if run_n == 5:
                    k += 1
                    t_bit = ref + k * BIT
                    s = level_at(ch, t_bit + 75)
                    if s == run_v:
                        errs.append(f"missing stuff bit after CRC at {t_bit}")
                    raw.append((t_bit, s))
                stuffing = False
            if stage_bits is not None and n == stage_bits + 10:
                break
            k += 1
            # resync on a falling edge strictly inside the next bit's window
            nxt = ref + k * BIT
            for (te, ve) in edges[pos + 1:]:
                if te > nxt + 75:
                    break
                if ve == 0 and te > t_bit + 75:
                    if te != nxt:
                        errs.append(f"edge at {te} off grid (expected {nxt})")
                    ref, k = te, 0
                    break
        frame_end = ref + k * BIT + BIT          # end of last EOF bit
        # all edges within the frame on grid from the SOF
        while pos < len(edges) and edges[pos][0] < frame_end:
            te = edges[pos][0]
            if abs((te - sof) - round((te - sof) / BIT) * BIT) > TOL:
                errs.append(f"edge at {te} not on the bit grid of SOF {sof}")
            pos += 1
        b = unst
        tail = b[stage_bits:] if stage_bits else []
        if tail != [1] * 10:
            # ACK slot is recessive here (no receiver on the model bench)
            errs.append(f"frame at {sof}: delimiters/ACK/EOF = {tail}")
        body = b[:stage_bits - 15]
        crc = int("".join(map(str, b[stage_bits - 15:stage_bits])), 2)
        if crc15(body) != crc:
            errs.append(f"frame at {sof}: CRC mismatch")
        ext = body[13]
        if ext:
            ident = int("".join(map(str, body[1:12] + body[14:32])), 2)
            if body[12] != 1:
                errs.append(f"frame at {sof}: SRR != 1")
            rtr = body[32]
            if body[33:35] != [0, 0]:
                errs.append(f"frame at {sof}: r1/r0 != 0")
            dlc = int("".join(map(str, body[35:39])), 2)
            dbits = body[39:]
        else:
            ident = int("".join(map(str, body[1:12])), 2)
            rtr = body[12]
            if body[14] != 0:
                errs.append(f"frame at {sof}: r0 != 0")
            dlc = int("".join(map(str, body[15:19])), 2)
            dbits = body[19:]
        data = [int("".join(map(str, dbits[i:i + 8])), 2) for i in range(0, len(dbits), 8)]
        dm = {"ext": ext, "id": ident, "rtr": rtr, "data": data}
        decoded.append((sof, dm, dlc))
        last_eof_end = frame_end
    for i, m in enumerate(msgs):
        if i >= len(decoded):
            errs.append(f"message {i} missing")
            continue
        sof, dm, dlc = decoded[i]
        want = dict(m, data=list(m["data"]))
        if dm != want or dlc != len(m["data"]):
            errs.append(f"message {i}: decoded {dm} dlc {dlc}, want {want}")
    if len(decoded) > len(msgs):
        errs.append(f"{len(decoded) - len(msgs)} extra frames")
    if last_eof_end is not None and end > last_eof_end:
        errs.append(f"edge at {end} after the last frame")
    for i, (sof, dm, dlc) in enumerate(decoded):
        gap = (sof - decoded[i - 1][0]) if i else sof
        print(f"frame {i}: SOF {sof} ext={dm['ext']} id={dm['id']:#x} rtr={dm['rtr']} dlc={dlc} "
              f"data={bytes(dm['data']).hex()}  (SOF-to-SOF {gap})")
    print("errors:" if errs else "OK: all frames decode, CRC ok, timing on grid", *errs[:30], sep="\n  ")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
