"""Second decoder's mechanical check (INVENTED-PREREG.md, "Second decoders").

    python3 kit/dec_check.py stranger/<work>/<id>

Loads <id>/dec2.py and checks only the mechanics: WIRES is set, decode()
returns (messages, problems) and does not raise on an idle capture, on
random noise or on an empty list, and decodes 4,000,000 idle samples in
under 20 s. It knows nothing about the protocol: whether your decoder is
right is for you to test, with a sender you write from SPEC.md.
"""
import importlib.util
import json
import os
import random
import sys
import time


def main(folder):
    spec = importlib.util.spec_from_file_location("dec2", os.path.join(folder, "dec2.py"))
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    bad = []
    n = len(getattr(d, "WIRES", []))
    if not 1 <= n <= 4 or d.WIRES == ["CHANGE-ME"]:
        bad.append("WIRES: 1-4 names, as SPEC.md")
    m = (1 << max(n, 1)) - 1
    rng = random.Random(1)
    noise = []
    while len(noise) < 300_000:
        noise += [rng.randrange(m + 1)] * rng.randrange(1, 200)
    for name, s in (("empty", []), ("idle 0", [0] * 100_000), ("idle all 1", [m] * 100_000),
                    ("noise", noise)):
        try:
            r = d.decode(s)
            msgs, problems = r
            json.dumps(list(msgs))
            [str(p) for p in problems]
            print(f"ok   {name}: {len(msgs)} messages, {len(problems)} problems")
        except Exception as e:      # noqa: BLE001
            bad.append(f"{name}: {e!r}")
            print(f"FAIL {name}: {e!r}")
    t = time.time()
    try:
        d.decode([m] * 4_000_000)
    except Exception as e:          # noqa: BLE001
        bad.append(f"long idle: {e!r}")
    dt = time.time() - t
    print(f"{'ok  ' if dt < 20 else 'FAIL'} 4,000,000 samples in {dt:.1f} s")
    if dt >= 20:
        bad.append("too slow")
    print("DEC_CHECK OK" if not bad else f"DEC_CHECK FAILED: {bad}")
    return 0 if not bad else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
