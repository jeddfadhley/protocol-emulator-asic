"""Own sender + tests for f12b dec2 (written from SPEC.md)."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode  # noqa: E402


def slots_of(msg):
    c = len(msg)
    out = []
    for r in range(12):
        row = [(v >> (11 - r)) & 1 for v in msg]
        row.append(1 - sum(row) % 2)
        out += row
    row = [bin(v).count("1") & 1 for v in msg]
    row.append(1 - sum(row) % 2)
    out += row
    assert len(out) == 13 * (c + 1)
    return out


def events(bursts, lead=300, gap=1000, sync=150, slot=50, low=50):
    """bursts: list of lists of frames (each frame: list of slot values).
    Returns (clk_edges, dat_edges, total) with nominal timing."""
    ce, de = [], []
    t = lead
    dat = 0
    for b in bursts:
        pulses = []
        for fr in b:
            pulses.append((sync, 1))
            pulses += [(slot, v) for v in fr]
        # DAT before first SYNC
        if pulses[0][1] != dat:
            de.append(t - 25)
            dat = pulses[0][1]
        for i, (h, v) in enumerate(pulses):
            ce.append(t)
            t += h
            ce.append(t)
            nxt = pulses[i + 1][1] if i + 1 < len(pulses) else 0
            if nxt != dat:
                de.append(t + 25)
                dat = nxt
            t += low if i + 1 < len(pulses) else gap
    return ce, de, t


def render(ce, de, total, scale=1.0, jitter=0, rng=None):
    def j(e):
        return round(e * scale) + (rng.randint(-jitter, jitter) if jitter else 0)
    total = round(total * scale)
    s = [0] * total
    for edges, bit in ((ce, 1), (de, 2)):
        ed = [j(e) for e in edges]
        for a, b in zip(ed[0::2], ed[1::2]):
            for i in range(a, b):
                s[i] |= bit
    return s


def main():
    rng = random.Random(3)
    fails = 0

    def expect(name, s, msgs=None, valid=True):
        nonlocal fails
        m, p = decode(s)
        ok = (not p) == valid and (msgs is None or m == msgs)
        if not ok:
            fails += 1
            print("FAIL", name, m[:3], p[:3])

    ex = slots_of([2748, 5])
    rows = " ".join("".join(map(str, ex[i:i + 3])) for i in range(0, 39, 3))
    assert rows == "100 001 100 001 100 001 100 100 100 111 001 010 100", rows
    ce, de, tot = events([[ex]])
    assert de[:6] == [275, 575, 975, 1175, 1575, 1775], de[:6]  # SYNC rise at 300
    expect("example", render(ce, de, tot), [[2748, 5]])
    for it in range(1500):
        msgs = []
        bursts = []
        for _ in range(rng.randint(1, 3)):
            b = []
            for _ in range(rng.randint(1, 3)):
                m = [rng.randrange(4096) for _ in range(rng.randint(1, 8))]
                msgs.append(m)
                b.append(slots_of(m))
            bursts.append(b)
        ce, de, tot = events(bursts, gap=rng.choice([600, 1000, 3000]))
        sc = rng.uniform(0.97, 1.03)
        expect(f"rand{it}", render(ce, de, tot, sc, 2, rng), msgs)
    # errors
    good = slots_of([7, 4000, 1])
    ce, de, tot = events([[good]])
    base = render(ce, de, tot)
    expect("base", base, [[7, 4000, 1]])
    expect("cut", base[:-600], valid=False)
    expect("cuthigh", base[:ce[-1] - 3], valid=False)
    expect("startnotidle", [2] + base, valid=False)
    expect("endnotidle", base + [2], valid=False)
    for k in (0, 5, 51):
        b = list(good)
        b[k] ^= 1
        ce2, de2, tot2 = events([[b]])
        expect(f"flip{k}", render(ce2, de2, tot2), valid=False)
    expect("K0", render(*events([[[]]])), valid=False)
    expect("K13", render(*events([[[1] * 13]])), valid=False)
    expect("K27", render(*events([[good[:26] + [0]]])), valid=False)
    # no SYNC first: burst of slots only
    ce2, de2, tot2 = events([[good]], sync=50)
    expect("nosync", render(ce2, de2, tot2), valid=False)
    expect("sync124", render(*events([[good]], sync=124)), valid=False)
    expect("sync125", render(*events([[good]], sync=125)), [[7, 4000, 1]])
    expect("sync175", render(*events([[good]], sync=175)), [[7, 4000, 1]])
    expect("sync176", render(*events([[good]], sync=176)), valid=False)
    expect("slot62", render(*events([[good]], slot=62)), [[7, 4000, 1]])
    expect("slot63", render(*events([[good]], slot=63)), valid=False)
    expect("slot37", render(*events([[good]], slot=37)), valid=False)
    expect("low38", render(*events([[good]], low=38)), [[7, 4000, 1]])
    expect("low63", render(*events([[good]], low=63)), valid=False)
    expect("gap499", render(*events([[good], [good]], gap=499)), valid=False)
    expect("gap500", render(*events([[good], [good]], gap=500)), [[7, 4000, 1]] * 2)
    # SYNC value 0: no DAT rise before SYNC
    ce2, de2, tot2 = events([[good]])
    expect("sync0", render(ce2, de2[1:], tot2), valid=False)
    # hold rule: move a DAT edge to 10 after a fall / 11 after
    for d, ok in ((10, False), (11, True), (-10, False), (-11, True)):
        de2 = list(de)
        f = ce[1]  # SYNC fall
        de2[1] = f + d if d > 0 else ce[3] + d  # a DAT edge near a fall
        s = render(ce, sorted(de2), tot)
        m, p = decode(s)
        hold = any("hold" in x for x in p)
        if hold == ok:
            fails += 1
            print("FAIL hold", d, p[:2])
    # swapped wires
    sw = [((v & 1) << 1) | (v >> 1) for v in base]
    expect("swapped", sw, valid=False)
    print("fails:", fails)
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
