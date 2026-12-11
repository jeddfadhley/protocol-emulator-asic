"""Independent CEC waveform checker for a run_handin.py trace (written from TASK.md).

    python3 stranger/cec/check.py MSGS.json TRACE.txt [--follower]

Decodes uio pin 0 and checks every limit TASK.md lists. With --follower the
trace is expected to include a follower pulling directly-addressed ACK bits low
(then ACK low times of ~1.5 ms are allowed and read as ACK = 0).
"""
import json
import sys

CLK_MS = 1 / 50_000.0          # 20 ns in ms


def edges(path, pin=0):
    lv, out = 1, []
    for line in open(path):
        n, v = line.split()
        b = int(v, 16) >> pin & 1
        if b != lv:
            out.append((int(n), b))
            lv = b
    return out


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ev = edges(sys.argv[2])
    follower = "--follower" in sys.argv
    errs = []
    lows = []                   # (fall clock, low length in clocks)
    for i in range(0, len(ev), 2):
        f, r = ev[i], ev[i + 1] if i + 1 < len(ev) else None
        assert f[1] == 0 and (r is None or r[1] == 1)
        lows.append((f[0], (r[0] - f[0]) if r else None))
    k, frames, last_ack = 0, [], None
    while k < len(lows):
        f0, w = lows[k]
        wms = w * CLK_MS
        if not 3.5 <= wms <= 3.9:
            errs.append(f"low at {f0} of {wms:.4f} ms is not a start bit")
            k += 1
            continue
        if last_ack is None:
            if f0 * CLK_MS < 12:
                errs.append(f"first start bit at {f0 * CLK_MS:.3f} ms < 12 ms")
        else:
            gap = (f0 - last_ack) * CLK_MS
            if gap < 19.2:
                errs.append(f"free time {gap:.3f} ms < 19.2 before start at {f0}")
        k += 1
        prev, prevkind = f0, "start"
        bits, blocks = [], []
        while k < len(lows):
            f, w = lows[k]
            per = (f - prev) * CLK_MS
            if prevkind == "start":
                if not 4.3 <= per <= 4.7:
                    errs.append(f"start period {per:.4f} ms at {prev}")
            elif not 2.05 <= per <= 2.75:
                if per > 2.75:
                    break       # not part of this frame
                errs.append(f"bit period {per:.4f} ms at {prev}")
            wms = w * CLK_MS
            is_ack = len(bits) % 10 == 9
            if 0.4 <= wms <= 0.8:
                b = 1
            elif 1.3 <= wms <= 1.7:
                b = 0
                if is_ack and not follower:
                    errs.append(f"ACK sent as 0 at {f}")
            else:
                errs.append(f"bit low {wms:.4f} ms at {f}")
                b = None
            bits.append((b, f))
            prev, prevkind = f, "bit"
            k += 1
            if len(bits) % 10 == 0:
                blk = [x[0] for x in bits[-10:]]
                blocks.append(blk)
                last_ack = bits[-1][1]
                if blk[8] == 1:
                    break       # EOM
        if len(bits) % 10:
            errs.append(f"frame at {f0}: {len(bits)} bits, not whole blocks")
        frames.append((f0, blocks))
    # compare with the messages
    if len(frames) != len(msgs):
        errs.append(f"{len(frames)} frames for {len(msgs)} messages")
    for i, (m, (f0, blocks)) in enumerate(zip(msgs, frames)):
        want = [m["src"] << 4 | m["dst"]] + list(m["data"])
        got = []
        for j, blk in enumerate(blocks):
            if None in blk:
                got.append(None)
                continue
            got.append(int("".join(map(str, blk[:8])), 2))
            eom = blk[8]
            if eom != (j == len(blocks) - 1):
                errs.append(f"frame {i} block {j}: EOM {eom}")
            if follower:
                exp_ack = 1 if m["dst"] == 15 else 0
                if blk[9] != exp_ack:
                    errs.append(f"frame {i} block {j}: ACK {blk[9]} expected {exp_ack}")
        if got != want:
            errs.append(f"frame {i}: got {got} want {want}")
        if len(blocks) > 16:
            errs.append(f"frame {i}: {len(blocks)} blocks")
    print(f"{len(frames)} frames decoded")
    for e in errs[:30]:
        print("ERROR:", e)
    print("OK" if not errs else f"{len(errs)} errors")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
