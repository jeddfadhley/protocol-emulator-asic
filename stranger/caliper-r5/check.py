"""Independent checker for the caliper waveform, written from TASK.md.

    python3 stranger/caliper/check.py MSGS.json TRACE.txt

Decodes packets from the trace (CLK = bit 8, DATA = bit 9) and checks every
timing limit TASK.md lists, then compares the words with the messages.
"""
import json
import sys

CLK_HZ = 50_000_000
US = CLK_HZ // 1_000_000   # clocks per us


def load_trace(path):
    ch = []
    for line in open(path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    return ch


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = load_trace(sys.argv[2])
    end = ch[-1][0] + 1
    errs = []
    # build CLK and DATA edge lists
    clk_ev, data_ev = [], []     # (clock, new level)
    pc = pd = None
    for n, v in ch:
        c, d = v >> 8 & 1, v >> 9 & 1
        if pc is None:
            if c:
                errs.append("CLK high at start of recording")
            pc, pd = c, d
            continue
        if c != pc:
            clk_ev.append((n, c))
            pc = c
        if d != pd:
            data_ev.append((n, d))
            pd = d
    data_changes = [n for n, _ in data_ev]

    def data_at(t):   # level of DATA during clock t
        lvl = ch[0][1] >> 9 & 1
        for n, d in data_ev:
            if n <= t:
                lvl = d
            else:
                break
        return lvl

    # pulses: (rise, fall)
    pulses = []
    rise = None
    for n, c in clk_ev:
        if c == 1:
            rise = n
        else:
            pulses.append((rise, n))
            rise = None
    if rise is not None:
        errs.append(f"CLK high at end ({rise})")
    # group into packets: pause >= 1 ms ends a packet
    packets = []
    for p in pulses:
        if packets and p[0] - packets[-1][-1][1] < 1000 * US:
            packets[-1].append(p)
        else:
            packets.append([p])
    words = []
    for k, pk in enumerate(packets):
        if len(pk) != 24:
            errs.append(f"packet {k}: {len(pk)} pulses")
        w = 0
        for i, (r, f) in enumerate(pk):
            hi = f - r
            if not 3 * US <= hi <= 13 * US:
                errs.append(f"packet {k} bit {i}: high {hi} clocks")
            if i:
                per = r - pk[i - 1][0]
                lo = r - pk[i - 1][1]
                if not 10 * US <= per <= 16 * US:
                    errs.append(f"packet {k} bit {i}: period {per}")
                if lo < 3 * US:
                    errs.append(f"packet {k} bit {i}: low {lo}")
            # DATA stable from r - 2us until f (may change at clock f)
            bad = [t for t in data_changes if r - 2 * US < t < f]
            if bad:
                errs.append(f"packet {k} bit {i}: DATA changes at {bad}")
            w |= data_at(r) << i
        words.append(w)
        if k:
            gap = pk[0][0] - packets[k - 1][0][0]
            if gap < 18_000 * US:
                errs.append(f"packet {k}: start-to-start {gap}")
    want = [(m["counts"] & 0xFFFFF) | m["negative"] << 20 | m["inch"] << 23 for m in msgs]
    if words != want:
        errs.append(f"words {[hex(w) for w in words]} != {[hex(w) for w in want]}")
    if end > 30_000_000:
        errs.append(f"recording {end} clocks > 30M")
    starts = [pk[0][0] for pk in packets]
    print(f"{len(packets)} packets; periods(us) {[(b - a) / US for a, b in zip(starts, starts[1:])]}")
    if packets:
        pk = packets[0]
        print(f"bit period {(pk[1][0] - pk[0][0]) / US} us, high {(pk[0][1] - pk[0][0]) / US} us, "
              f"first-data-setup {(pk[0][0] - max([t for t in data_changes if t <= pk[0][0]] or [0])) / US} us")
    print(f"recording {end} clocks")
    print("\n".join(errs) if errs else "ALL OK")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
