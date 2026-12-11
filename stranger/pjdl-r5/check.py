"""Check a run_handin.py trace against TASK.md (PJDL mode 1 at 50 MHz).

    python3 stranger/pjdl/check.py MSGS.json TRACE.txt

1. Decoder (does not look at the messages): finds frames on pin 8, syncs on
   every pad's falling edge, samples each bit in its middle, and reads
   3 frame-initializer pads then bytes LSB first.
2. Timing: every edge of a frame, measured from the latest pad's falling edge
   (the first pad from its rising edge), within +-5% of nominal; every pad
   116 us +-5%; idle low >= 512 us before each frame (from the start or the
   previous frame's last data bit end); no other edges; run <= 54e6 clocks.
3. Compares the decoded frames with MSGS.json.
"""
import json
import sys

BIT, PAD = 2200, 5800
IDLE = 25600
TOL = 0.05
PINBIT = 8


def load(path):
    edges, last, end = [], 0, 0
    for line in open(path):
        n, v = line.split()
        n, v = int(n), int(v, 16)
        lvl = v >> PINBIT & 1
        if n == 0:
            last = lvl
            init = lvl
            continue
        if lvl != last:
            edges.append((n, lvl))
            last = lvl
        end = n
    return init, edges, end


def near(actual, nominal):
    return abs(actual - nominal) <= TOL * nominal


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    init, edges, end = load(sys.argv[2])
    errs = []
    lvl_at = {}
    # level function
    import bisect
    times = [e[0] for e in edges]

    def level(t):
        i = bisect.bisect_right(times, t) - 1
        return init if i < 0 else edges[i][1]

    # first falling edge (setup bringing the line low) if the line starts high
    i = 0
    low_since = 0
    if init == 1:
        if not edges or edges[0][1] != 0:
            errs.append("line never goes low")
            print("\n".join(errs)); return 1
        low_since = edges[0][0]
        i = 1
    frames = []
    while i < len(edges):
        t_r, l = edges[i]
        assert l == 1
        if t_r - low_since < IDLE:
            errs.append(f"idle before frame at {t_r}: {(t_r - low_since)/50:.1f} us < 512 us")
        # first pad: falling edge measured from its rising edge
        t_f = edges[i + 1][0]
        if not near(t_f - t_r, PAD):
            errs.append(f"first pad at {t_r}: {(t_f - t_r)/50:.2f} us")
        i += 1  # now at falling edge index
        sync = t_f
        pads = 1
        data = []
        nominal_edges = []
        # walk the frame
        while True:
            # after a pad's falling edge: sync low bit [sync, sync+BIT)
            if pads < 4:  # 3 initializer pads, then the first byte's pad
                # next pad rises at sync + BIT, falls at sync + BIT + PAD
                nxt = [(sync + BIT, 1), (sync + BIT + PAD, 0)]
                # check edges
                for (nt, nl) in nxt:
                    i += 1
                    if i >= len(edges):
                        errs.append(f"frame at {t_r}: ends inside initializer"); break
                    at, al = edges[i]
                    if al != nl or not near(at - sync, nt - sync):
                        errs.append(f"init edge at {at} (lvl {al}): {(at-sync)/50:.2f} us after sync, nominal {(nt-sync)/50:.0f}")
                # pad width check
                if i < len(edges):
                    if not near(edges[i][0] - edges[i - 1][0], PAD):
                        errs.append(f"pad at {edges[i-1][0]}: {(edges[i][0]-edges[i-1][0])/50:.2f} us")
                    sync = edges[i][0]
                pads += 1
                continue
            # a byte or the end: sample data bits relative to sync
            bits = [level(sync + BIT * k + BIT // 2) for k in range(1, 9)]
            if level(sync + BIT // 2) != 0:
                errs.append(f"sync bit high at {sync}")
            # nominal waveform after sync: low for 1 bit, then data bits
            seq = [0] + bits
            # what comes after: pad (high) or end (low forever)
            after = level(sync + 9 * BIT + BIT // 2)
            # check edges in (sync, sync+9*BIT + ...] against nominal
            prev = 0
            nom = []
            for k, b in enumerate(seq):
                if b != prev:
                    nom.append((sync + k * BIT, b))
                prev = b
            if after == 1:
                if prev != 1:
                    nom.append((sync + 9 * BIT, 1))
                nom.append((sync + 9 * BIT + PAD, 0))
            else:
                if prev != 0:
                    nom.append((sync + 9 * BIT, 0))
            for (nt, nl) in nom:
                i += 1
                if i >= len(edges):
                    errs.append(f"missing edge near {nt}"); break
                at, al = edges[i]
                if al != nl or not near(at - sync, nt - sync):
                    errs.append(f"edge at {at} lvl {al}: {(at-sync)/50:.2f} us after sync {sync}, nominal {(nt-sync)/50:.0f} us")
            data.append(sum(b << k for k, b in enumerate(bits)))
            if after == 1:
                # pad width: from its rising edge (if visible) to falling
                fall = edges[i][0] if i < len(edges) else None
                if seq[-1] == 0 and fall is not None:
                    if not near(fall - edges[i - 1][0], PAD):
                        errs.append(f"pad at {edges[i-1][0]}: {(fall-edges[i-1][0])/50:.2f} us")
                if fall is not None:
                    sync = fall
                continue
            # end of frame
            low_since = sync + 9 * BIT if seq[-1] == 0 else edges[i][0]
            break
        frames.append(data)
        i += 1
    if end > 54_000_000:
        errs.append(f"run {end} clocks > 54e6")
    print(f"{len(frames)} frames decoded, trace ends at clock {end}")
    if frames != msgs:
        errs.append("decoded frames differ from messages")
        for k, (a, b) in enumerate(zip(frames, msgs)):
            if a != b:
                errs.append(f"  frame {k}: got {a[:12]} want {b[:12]}")
        if len(frames) != len(msgs):
            errs.append(f"  {len(frames)} frames, {len(msgs)} messages")
    print("\n".join(errs) if errs else "OK: all frames decoded, all timing within limits")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
