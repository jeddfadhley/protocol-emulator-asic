"""Test signal generator for the USB PD receiver (written from TASK.md).

    python3 siggen.py OUTPREFIX [--seed N] [--corner fast|slow|mixed]
                      [--jitter 0.015] [--n 15]

Writes OUTPREFIX.sig.txt and OUTPREFIX.msgs.json for stranger/kit/run_receive.py.
Each packet: preamble (64 alternating bits from 0), ordered set, header,
data objects, CRC-32, EOP (4b5b, LS nibble first, bit 0 first), BMC with one
transition at every bit start and one mid-bit for a 1, a final transition
after EOP and, if the line is then high, a return low half a UI later.
Timing per packet: rate 270..330 kbit/s, the part after the preamble off by
up to +-0.25 %, every edge off by up to +-jitter UI (uniform), rounded to the
20 ns clock; gaps 25..195 us.
"""
import argparse
import json
import random
import zlib

CLK = 50e6
ENC = [0b11110, 0b01001, 0b10100, 0b10101, 0b01010, 0b01011, 0b01110, 0b01111,
       0b10010, 0b10011, 0b10110, 0b10111, 0b11010, 0b11011, 0b11100, 0b11101]
S1, S2, S3, R1, R2, EOP = 0b11000, 0b10001, 0b00110, 0b00111, 0b11001, 0b01101
ORDERED = {"SOP": (S1, S1, S1, S2), "SOP'": (S1, S1, S3, S3), "SOP''": (S1, S3, S1, S3),
           "SOP'_Debug": (S1, R2, R2, S3), "SOP''_Debug": (S1, R2, S3, S2),
           "Hard_Reset": (R1, R1, R1, R2), "Cable_Reset": (R1, S1, R1, S3)}


def sym_bits(code):
    return [(code >> i) & 1 for i in range(5)]


def packet_bits(msg):
    """(preamble bits, rest bits)."""
    pre = [i & 1 for i in range(64)]
    rest = []
    for k in ORDERED[msg["sop"]]:
        rest += sym_bits(k)
    if msg["header"] is None:
        return pre, rest
    body = msg["header"].to_bytes(2, "little")
    for d in msg["data"]:
        body += d.to_bytes(4, "little")
    crc = zlib.crc32(body)
    for byte in body + crc.to_bytes(4, "little"):
        rest += sym_bits(ENC[byte & 15]) + sym_bits(ENC[byte >> 4])
    rest += sym_bits(EOP)
    return pre, rest


def payload_bits(msg):
    return 3 if msg["header"] is None else 3 + 16 + 32 * len(msg["data"])


def bmc_edges(pre, rest, t0, ui_pre, ui_rest, jit, rng):
    """Edge times (float clocks) of one packet starting at t0, and level after."""
    ideal = []
    t = t0
    for bits, ui in ((pre, ui_pre), (rest, ui_rest)):
        for b in bits:
            ideal.append(t)
            if b:
                ideal.append(t + ui / 2)
            t += ui
    ideal.append(t)                 # the transition after the last bit
    n_level = len(ideal) % 2        # line starts low; odd number of edges -> high
    if n_level:
        ideal.append(t + ui_rest / 2)
    out = [e + rng.uniform(-jit, jit) * (ui_rest if e > t0 + 64 * ui_pre else ui_pre)
           for e in ideal]
    return out, t + (ui_rest / 2 if n_level else 0)


def random_msgs(rng, n):
    msgs = []
    kinds = ["SOP", "SOP'", "SOP''", "SOP'_Debug", "SOP''_Debug", "Hard_Reset", "Cable_Reset"]
    while len(msgs) < n:
        sop = rng.choice(kinds + ["SOP"] * 3)
        if sop in ("Hard_Reset", "Cable_Reset"):
            msgs.append({"sop": sop, "header": None, "data": []})
            continue
        nd = rng.randint(0, 7)
        hdr = rng.getrandbits(16) & ~(7 << 12) | nd << 12
        if sop.endswith("Debug") is False and (hdr & 0x1F) == 1 and nd == 0:
            hdr ^= 2            # keep GoodCRC for the replies
        m = {"sop": sop, "header": hdr, "data": [rng.getrandbits(32) for _ in range(nd)]}
        msgs.append(m)
        if not sop.endswith("Debug") and len(msgs) < n:
            gc = (rng.getrandbits(16) & 0x0FE0) | 0x0001   # GoodCRC: 0 objects
            msgs.append({"sop": sop, "header": gc, "data": []})
    return msgs[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--corner", default="mixed")
    ap.add_argument("--jitter", type=float, default=0.015)
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--maxdata", action="store_true", help="every non-GoodCRC message has 7 objects")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    msgs = random_msgs(rng, a.n)
    if a.maxdata:
        for m in msgs:
            if m["header"] is not None and m["header"] & 0x1F != 1:
                m["header"] = m["header"] & ~(7 << 12) | 7 << 12
                m["data"] = [rng.getrandbits(32) for _ in range(7)]
    edges = []
    t = 1000 + 25e-6 * CLK + rng.uniform(0, 500)
    for i, m in enumerate(msgs):
        if a.corner == "fast":
            rate = 330e3
        elif a.corner == "slow":
            rate = 270e3
        else:
            rate = rng.uniform(270e3, 330e3)
        ui_pre = CLK / rate
        r2 = min(330e3, max(270e3, rate * (1 + rng.uniform(-0.0025, 0.0025))))
        if a.corner in ("fast", "slow"):
            r2 = rate
        ui_rest = CLK / r2
        pre, rest = packet_bits(m)
        e, tend = bmc_edges(pre, rest, t, ui_pre, ui_rest, a.jitter, rng)
        edges += e
        gap = rng.choice([25e-6, 195e-6, rng.uniform(25e-6, 195e-6)]) * CLK
        t = tend + gap
    total = int(t + 3000)
    lines = ["0 000000"]
    level = 0
    last = 0
    for e in edges:
        c = int(round(e))
        level ^= 1
        if c <= last:
            c = last + 1
        lines.append(f"{c} {level << 16:06x}")
        last = c
    assert level == 0
    lines.append(f"{total} 000000")
    with open(a.out + ".sig.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(a.out + ".msgs.json", "w") as f:
        json.dump([{"msg": m, "bits": payload_bits(m)} for m in msgs], f)


if __name__ == "__main__":
    main()
