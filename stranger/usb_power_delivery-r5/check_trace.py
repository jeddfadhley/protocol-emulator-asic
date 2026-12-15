"""My own checker (not the judge): decode a run_handin.py trace of CC (pin 8)
as USB PD BMC and check it against TASK.md.

    python3 check_trace.py MSGS.json TRACE.txt
    python3 check_trace.py --gen N SEED > MSGS.json     (random messages)
"""
import json
import random
import sys
import zlib

CLK_NS = 20
PIN = 8
DEC = {"11110": 0, "01001": 1, "10100": 2, "10101": 3, "01010": 4, "01011": 5, "01110": 6,
       "01111": 7, "10010": 8, "10011": 9, "10110": 10, "10111": 11, "11010": 12, "11011": 13,
       "11100": 14, "11101": 15, "11000": "S1", "10001": "S2", "01101": "EOP"}


def gen(n, seed):
    r = random.Random(seed)
    out = []
    for i in range(n):
        k = [0, 7, 1, 2, 3, 4, 5, 6][i % 8] if i < 8 else r.randrange(8)
        data = [r.choice([0, 0xFFFFFFFF, r.getrandbits(32)]) for _ in range(k)]
        h = r.getrandbits(16) & ~(7 << 12) | k << 12
        if r.random() < 0.5:
            h &= 0x7FFF
        out.append({"msg": {"header": h, "data": data}, "bits": 16 + 32 * k})
    return out


def edges_of(trace):
    ed, last = [], 0
    for line in open(trace):
        c, v = line.split()
        lvl = int(v, 16) >> PIN & 1
        if lvl != last:
            ed.append((int(c), lvl))
            last = lvl
    return ed, last


def check(msgs, trace):
    ed, final = edges_of(trace)
    errs = []
    if final != 0:
        errs.append("line not low at the end")
    i, frames = 0, []
    while i < len(ed):
        if ed[i][1] != 1:
            errs.append(f"frame at {ed[i][0]} starts with a falling edge")
        # BMC decode: cell boundaries
        t0 = ed[i][0]
        bits, cells, j = [], [], i
        start = ed[j][0]
        sym_bits = None
        while True:
            # next edge after the cell start
            if j + 1 >= len(ed):
                errs.append("frame ends mid-cell"); break
            d = ed[j + 1][0] - start
            if d < 120:                 # mid-cell edge: a 1
                if j + 2 >= len(ed):
                    errs.append("frame ends after a mid edge"); break
                end = ed[j + 2][0]
                if end - start > 250:
                    errs.append(f"1 without its end at {start}"); break
                bits.append(1); cells.append((start, end, ed[j + 1][0] - start)); j += 2
            else:
                end = ed[j + 1][0]
                if end - start > 250:
                    errs.append(f"cell too long at {start}"); break
                bits.append(0); cells.append((start, end, None)); j += 1
            start = end
            # EOP after preamble+SOP and whole symbols?
            if len(bits) >= 64 + 20 and (len(bits) - 64) % 5 == 0 and \
                    "".join(map(str, reversed(bits[-5:]))) == "01101":
                break
        # j is the trailing edge index
        trail = ed[j][0]
        k = j + 1
        if ed[j][1] == 1:
            if k >= len(ed) or ed[k][1] != 0:
                errs.append("trailing edge high and never back low")
            else:
                gap = (ed[k][0] - trail) * CLK_NS / 1000
                if gap > 23:
                    errs.append(f"tEndDriveBMC {gap} us")
                k += 1
        if k < len(ed):
            g = (ed[k][0] - trail) * CLK_NS / 1000
            if g < 25:
                errs.append(f"tInterFrameGap {g:.2f} us")
        frames.append((bits, cells))
        i = k
    if len(frames) != len(msgs):
        errs.append(f"{len(frames)} frames for {len(msgs)} messages")
    for n, ((bits, cells), it) in enumerate(zip(frames, msgs)):
        m = it["msg"]
        e = []
        pre = bits[:64]
        if pre != [0, 1] * 32:
            e.append("preamble")
        syms = []
        for s in range(64, len(bits), 5):
            code = "".join(map(str, reversed(bits[s:s + 5])))
            syms.append(DEC.get(code, "BAD:" + code))
        if syms[:4] != ["S1", "S1", "S1", "S2"]:
            e.append(f"SOP {syms[:4]}")
        if syms[-1] != "EOP":
            e.append("EOP")
        nib = syms[4:-1]
        if any(not isinstance(x, int) for x in nib) or len(nib) % 8 != 4:
            e.append(f"bad payload symbols {nib}")
        else:
            val = lambda ns: sum(v << 4 * q for q, v in enumerate(ns))
            hdr = val(nib[:4])
            objs = [val(nib[4 + 8 * q: 12 + 8 * q]) for q in range((len(nib) - 4) // 8)]
            crc, objs = objs[-1], objs[:-1]
            if hdr != m["header"] or objs != m["data"]:
                e.append(f"payload {hdr:#x} {objs} != {m}")
            raw = hdr.to_bytes(2, "little") + b"".join(o.to_bytes(4, "little") for o in objs)
            if crc != zlib.crc32(raw):
                e.append(f"CRC {crc:#x} != {zlib.crc32(raw):#x}")
        uis = [(b - a) * CLK_NS / 1000 for a, b, _ in cells]
        if not all(3.03 <= u <= 3.70 for u in uis):
            e.append(f"UI out of range {min(uis)}..{max(uis)}")
        halves = {h for _, _, h in cells if h is not None}
        pr = 64 / ((cells[63][1] - cells[0][0]) * CLK_NS * 1e-9)
        rest = (len(cells) - 64) / ((cells[-1][1] - cells[64][0]) * CLK_NS * 1e-9)
        if abs(rest / pr - 1) > 0.0025 or not 270e3 <= pr <= 330e3:
            e.append(f"rate {pr} vs {rest}")
        print(f"frame {n}: {len(bits)} bits, {len(m['data'])} objs, UI {min(uis):.3f}-{max(uis):.3f} us,"
              f" half {sorted(halves)} clk, rate {pr:.0f}/{rest:.0f} b/s, start {cells[0][0]}"
              + (" ERR " + "; ".join(e) if e else " ok"))
        errs += [f"frame {n}: {x}" for x in e]
    print("RESULT:", "PASS" if not errs else "FAIL " + " | ".join(errs[:10]))
    return not errs


if __name__ == "__main__":
    if sys.argv[1] == "--gen":
        print(json.dumps(gen(int(sys.argv[2]), int(sys.argv[3]))))
    else:
        sys.exit(0 if check(json.load(open(sys.argv[1])), sys.argv[2]) else 1)
