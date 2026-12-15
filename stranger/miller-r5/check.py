"""Independent checker for the miller hand-in, written from TASK.md.

    python3 stranger/miller/check.py MSGS.json TRACE.txt

Reads the run_handin.py trace (pin 8 = uo_out[0]), checks pause lengths,
the n x 64/fc grid of every frame (one fc in 13.56 MHz +/- 7 kHz, +/- 1
clock), gaps, the final level, and decodes modified Miller back to the
messages (S, data LSB first, odd parity per byte, E).
"""
import json
import sys

CLK = 50e6
FC0, TOL = 13.56e6, 7e3
H_LO, H_HI = 64 * CLK / (FC0 + TOL), 64 * CLK / (FC0 - TOL)   # half-bit in clocks
T1_LO, T1_HI = 28 * CLK / (FC0 + TOL) - 1, 40.5 * CLK / (FC0 - TOL) + 1


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16) >> 8 & 1))
    end = ch[-1][0]
    # the recording: level segments of pin 8
    lv = [(n, b) for i, (n, b) in enumerate(ch) if i == 0 or b != ch[i - 1][1]]
    # keep only level changes of pin 8
    seg = []
    for n, b in ch:
        if not seg or seg[-1][1] != b:
            seg.append((n, b))
    errs = []
    if seg[-1][1] != 1:
        errs.append("line not high at the end")
    pauses = []   # (start, length)
    for i, (n, b) in enumerate(seg):
        if b == 0 and n > 0:
            stop = seg[i + 1][0] if i + 1 < len(seg) else None
            if stop is None:
                errs.append(f"pause at {n} never ends")
                continue
            pauses.append((n, stop - n))
    first_high = next(n for n, b in seg if b == 1)
    for s, L in pauses:
        if not T1_LO <= L <= T1_HI:
            errs.append(f"pause at {s}: length {L} clocks outside {T1_LO:.1f}..{T1_HI:.1f}")
    # split into frames: a new frame when the gap from the last pause is > 3 bits
    frames, cur = [], []
    for s, L in pauses:
        if cur and s - cur[-1][0] > 6 * 236 * 1.2:
            frames.append(cur)
            cur = []
        cur.append((s, L))
    if cur:
        frames.append(cur)
    if len(frames) != len(msgs):
        errs.append(f"{len(frames)} frames for {len(msgs)} messages")
    prev_last = None
    for fi, (fr, msg) in enumerate(zip(frames, msgs)):
        s0 = fr[0][0]
        # gap before S
        if prev_last is None:
            if s0 - first_high < 2 * 2 * H_LO:
                errs.append(f"frame {fi}: only {s0 - first_high} clocks of carrier before first S")
        # grid: find h in [H_LO, H_HI] with all |d - k h| <= 1
        ks, ok = [], None
        steps = 2000
        for j in range(steps + 1):
            h = H_LO + (H_HI - H_LO) * j / steps
            kk = [round((s - s0) / h) for s, _ in fr]
            if all(abs((s - s0) - k * h) <= 1.0 for (s, _), k in zip(fr, kk)):
                ok, ks = h, kk
                break
        if ok is None:
            errs.append(f"frame {fi}: pauses not on one n x 64/fc grid")
            continue
        slots = set(ks)
        if len(slots) != len(ks):
            errs.append(f"frame {fi}: two pauses in one half bit")
        # decode Miller: bit k covers half slots 2k, 2k+1; k = 0 is S
        last = max(ks)
        if 0 not in slots:
            errs.append(f"frame {fi}: S missing")
        bits, prev, k = [], 0, 1
        while True:
            a, b = 2 * k in slots, 2 * k + 1 in slots
            if a and b:
                errs.append(f"frame {fi}: bit {k} has two pauses")
                break
            if b:
                bit = 1
            elif a:
                if prev == 1:
                    errs.append(f"frame {fi}: Z after a 1 at bit {k}")
                bit = 0
            else:
                if prev == 0:      # Y after a 0: the 0 before was E
                    break
                bit = 0
            bits.append(bit)
            prev = bit
            k += 1
            if 2 * k > last + 4:
                break
        if not bits or bits[-1] != 0:
            errs.append(f"frame {fi}: no E")
            continue
        end_k = k                     # bit index of the Y after E
        if any(sl >= 2 * end_k for sl in slots):
            errs.append(f"frame {fi}: pauses after E")
        bits = bits[:-1]
        # last pause and gap to the next S
        lp = max(s for s, _ in fr)
        if fi + 1 < len(frames):
            nxt = frames[fi + 1][0][0]
            need = 4 * 2 * ok if (lp - s0) / ok % 2 < 0.5 else 4.5 * 2 * ok
            if nxt - lp < need - 1:
                errs.append(f"frame {fi}: next S {nxt - lp} clocks after last pause (< {need:.0f})")
        # compare
        if "short" in msg:
            exp = [(msg["short"] >> i) & 1 for i in range(7)]
        else:
            exp = []
            for byte in msg["data"]:
                bb = [(byte >> i) & 1 for i in range(8)]
                exp += bb + [1 - sum(bb) % 2]
        if bits != exp:
            errs.append(f"frame {fi}: decoded {len(bits)} bits != expected {len(exp)} ({msg})")
        prev_last = lp
    print(f"{len(frames)} frames, {len(pauses)} pauses, pause lengths "
          f"{sorted(set(L for _, L in pauses))}, recording {end} clocks")
    for e in errs[:30]:
        print("ERROR", e)
    print("OK" if not errs else f"{len(errs)} errors")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
