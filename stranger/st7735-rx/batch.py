"""Batch test (development tool): generate signals, check them against
TASK.md's timing rules with an independent reference decoder, play them
into the hand-in with run_receive.py.

    python3 batch.py N [corner ...] [--slow 220] [--lens a,b,..]
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
CSX, SCL, SDA, DCX = 16, 17, 18, 19


def decode(sig_path):
    rows = [l.split() for l in open(sig_path)]
    rows = [(int(a), int(v, 16)) for a, v in rows]
    n = rows[-1][0]
    s = []
    for (c0, v), (c1, _) in zip(rows, rows[1:]):
        s += [v] * (c1 - c0)
    b = lambda t, k: s[t] >> k & 1
    st = {"hi": 99, "lo": 99, "rr": 99, "ff": 99, "csxhi": 999, "csx2r": 999, "f2csx": 999}
    frames, bits, last_r, last_f, last_csx_rise, last_csx_fall = [], None, None, None, None, None
    dcx_bits = []
    for t in range(1, n):
        if b(t, CSX) != b(t - 1, CSX):
            if b(t, CSX) == 0:
                bits, dcx_bits, last_csx_fall = [], [], t
                if last_csx_rise is not None:
                    st["csxhi"] = min(st["csxhi"], t - last_csx_rise)
            else:
                assert len(bits) % 8 == 0 and bits, "frame not whole bytes"
                st["f2csx"] = min(st["f2csx"], t - last_f)
                frames.append((bits, dcx_bits))
                bits, last_csx_rise = None, t
        for k in (SDA, DCX):
            if b(t, k) != b(t - 1, k) and not b(t, CSX):
                assert not b(t, SCL), f"line {k} changes at {t} with SCL high"
        if b(t, SCL) and not b(t - 1, SCL):
            assert not b(t, CSX) and not b(t - 1, CSX), f"rise at {t} with CSX high"
            assert b(t - 1, SDA) == b(t, SDA), f"no SDA setup at {t}"
            if last_r is not None and last_r > (last_csx_fall or 0):
                st["rr"] = min(st["rr"], t - last_r)
                st["lo"] = min(st["lo"], t - last_f)
            else:
                st["csx2r"] = min(st["csx2r"], t - last_csx_fall)
            last_r = t
            bits.append(b(t, SDA))
            dcx_bits.append(b(t, DCX))
        if not b(t, SCL) and b(t - 1, SCL):
            if last_f is not None and last_f > (last_csx_fall or 0):
                st["ff"] = min(st["ff"], t - last_f)
            st["hi"] = min(st["hi"], t - last_r)
            last_f = t
    msgs = []
    for bits, dcs in frames:
        byts = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
        for i in range(0, len(bits), 8):
            assert len(set(dcs[i:i + 8])) == 1 and dcs[i] == (1 if i else 0), "D/CX wrong"
        msgs.append({"cmd": byts[0], "params": byts[1:]})
    return msgs, st


def main():
    args = sys.argv[1:]
    slow = []
    if "--slow" in args:
        i = args.index("--slow")
        slow = ["--slow", args[i + 1]]
        del args[i:i + 2]
    lens = []
    if "--lens" in args:
        i = args.index("--lens")
        lens = ["--lens", args[i + 1]]
        del args[i:i + 2]
    n = int(args[0])
    corners = args[1:] or ["rand", "fast", "slow", "mixed"]
    bad = 0
    for corner in corners:
        for seed in range(n):
            d = os.path.join(TOP, ".tmp", f"b_{corner}_{seed}")
            subprocess.run([sys.executable, os.path.join(HERE, "gen_signal.py"), d, str(seed), corner] + lens,
                           check=True, capture_output=True)
            want = [it["msg"] for it in json.load(open(os.path.join(d, "msgs.json")))]
            ref, st = decode(os.path.join(d, "signal.txt"))
            assert ref == want, f"generator/reference mismatch {corner} {seed}"
            assert st["hi"] >= 1 and st["lo"] >= 1 and st["rr"] >= 4 and st["ff"] >= 4, st
            p = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_receive.py"), "st7735",
                                os.path.join(d, "signal.txt"), os.path.join(d, "msgs.json")] + slow,
                               capture_output=True, text=True)
            lines = [l for l in p.stdout.splitlines() if not l.startswith("returned")]
            ok = p.returncode == 0
            bad += not ok
            print(f"{corner:5s} {seed:3d} {'PASS' if ok else 'FAIL'} {st} | " + " | ".join(lines), flush=True)
    print("failures:", bad)


if __name__ == "__main__":
    main()
