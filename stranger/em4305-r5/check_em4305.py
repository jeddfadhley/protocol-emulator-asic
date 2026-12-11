"""Independent checker for the EM4305 downlink waveform (written from TASK.md).

    python3 stranger/em4305/check_em4305.py MSGS.json TRACE.txt

TRACE.txt is run_handin.py's --trace output; the antenna is bit 8.
Checks every limit TASK.md lists and decodes the bits, which must equal
the expected frames built here from the messages.
"""
import json
import sys

PIN = 8


def expected_bits(msg):
    def par(bits):
        return sum(bits) & 1
    c = {"login": [0, 0, 1], "write": [0, 1, 0], "protect": [1, 1, 0]}[msg["cmd"]]
    bits = [0] + c + [par(c)]
    if msg["cmd"] == "write":
        a = [(msg["addr"] >> i) & 1 for i in range(4)] + [0, 0]
        bits += a + [par(a)]
    w = msg["password"] if msg["cmd"] == "login" else msg["data"]
    d = [(w >> i) & 1 for i in range(32)]
    for r in range(4):
        row = d[8 * r:8 * r + 8]
        bits += row + [par(row)]
    bits += [d[j] ^ d[j + 8] ^ d[j + 16] ^ d[j + 24] for j in range(8)]
    return bits + [0]


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    last = None
    end = 0
    for line in open(trace_path):
        n, v = line.split()
        n, b = int(n), (int(v, 16) >> PIN) & 1
        end = n
        if b != last:
            ch.append((n, b))
            last = b
    errs = []
    rises = [n for n, b in ch if b == 1]
    falls = [n for n, b in ch if b == 0 and n > 0]
    if ch[0][1] == 0 and ch[0][0] == 0:
        pass
    # pair each rise with the following fall
    fi = 0
    cycles = []                       # (rise, fall)
    for r in rises:
        while fi < len(falls) and falls[fi] <= r:
            fi += 1
        if fi >= len(falls):
            if r != rises[-1]:
                errs.append(f"rise at {r} never falls")
            break                     # the trace ends during this high half
        cycles.append((r, falls[fi]))
    # bursts: lists of consecutive cycles; stops between them
    bursts, stops = [[cycles[0]]], []
    for (r0, f0), (r1, f1) in zip(cycles, cycles[1:]):
        hi = f0 - r0
        if not 180 <= hi <= 220:
            errs.append(f"high half {hi} at {r0}")
        per = r1 - r0
        if 396 <= per <= 404:
            bursts[-1].append((r1, f1))
        else:
            off = (r1 - f0) - 200
            stops.append((f0, off))
            bursts.append([(r1, f1)])
    hi = cycles[-1][1] - cycles[-1][0]
    if not 180 <= hi <= 220:
        errs.append(f"last high half {hi}")
    tail_low = end - cycles[-1][1]
    # classify
    frames, cur = [], None
    for i, (t, off) in enumerate(stops):
        before = len(bursts[i])
        after = len(bursts[i + 1])
        if 21600 <= off <= 22400:
            if before < 400:
                errs.append(f"only {before} periods before FFS at {t}")
            if cur is not None:
                errs.append(f"FFS at {t} inside a frame")
            cur = {"t": t, "bits": [], "off": [off]}
            frames.append(cur)
            # first bit's burst
            pending = after
        elif 6000 <= off <= 6800:
            if cur is None:
                errs.append(f"write gap at {t} outside a frame")
                continue
            cur["off"].append(off)
        else:
            errs.append(f"field stop of {off} clocks at {t}")
            continue
        # the burst after this stop: 16 + 32k cycles => k ones then a 0,
        # or >= 400 periods to end the frame (only after a gap)
        if cur is None:
            continue
        if i + 1 < len(stops):
            # next stop exists: the burst between is either bits or the inter-frame field
            nxt_off = stops[i + 1][1]
            if 21600 <= nxt_off <= 22400 or after >= 400 and (after - 16) % 32 != 0:
                pass
        if 21600 <= off <= 22400 or 6000 <= off <= 6800:
            nxt_is_gap = i + 1 < len(stops) and 6000 <= stops[i + 1][1] <= 6800
            if nxt_is_gap:
                if (after - 16) % 32 or after < 16:
                    errs.append(f"burst of {after} cycles after {t} is not 16 + 32k")
                else:
                    cur["bits"] += [1] * ((after - 16) // 32) + [0]
            else:
                # end of the frame: field must stay on >= 400 periods
                if 6000 <= off <= 6800 and after < 400 and i + 1 < len(stops):
                    errs.append(f"only {after} periods after the frame at {t}")
                if not (6000 <= off <= 6800):
                    errs.append(f"frame at {t} has no bits")
                last_burst_clocks = after * 400
                cur["after"] = after
                cur = None
    if cur is not None:
        errs.append("unterminated frame")
    # last burst runs to the end of trace?
    if tail_low > 600:
        errs.append(f"field off for the last {tail_low} clocks of the trace")
    got = [f["bits"] for f in frames]
    want = [expected_bits(m) for m in msgs]
    if len(got) != len(want):
        errs.append(f"{len(got)} frames, expected {len(want)}")
    for k, (g, w) in enumerate(zip(got, want)):
        if g != w:
            errs.append(f"frame {k}: bits\n  got  {''.join(map(str, g))}\n  want {''.join(map(str, w))}")
    offs = sorted({o for f in frames for o in f["off"]})
    print(f"{len(cycles)} carrier cycles, {len(stops)} field stops, {len(frames)} frames")
    print("field-off times seen:", offs)
    print("periods of field after each frame:", [f.get("after") for f in frames])
    print("high halves:", sorted({f - r for r, f in cycles}),
          "periods:", sorted({r1 - r0 for (r0, _), (r1, _) in zip(cycles, cycles[1:]) if r1 - r0 < 1000}))
    print("first burst (periods before first FFS):", len(bursts[0]), "trace end:", end)
    for k, f in enumerate(frames):
        print(f"frame {k}: {len(f['bits'])} bits {''.join(map(str, f['bits']))}")
    print("ERRORS:" if errs else "OK: every frame matches, all limits met")
    for e in errs:
        print("  ", e)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
