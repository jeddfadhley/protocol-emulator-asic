"""Receive round: prove a hidden test before any receive firmware exists.

    python3 selftest.py path/to/hidden.py        # from anywhere

For each of three fixed seeds it draws the hidden test's messages and checks:

  signal   H.stimulus(msgs, rng) with timing drawn inside the tolerance:
           the real decoder must show exactly H.expected(msgs), with no
           warning or error annotation
  corners  the same at every tolerance corner in H.CORNERS (at least two)
  varied   two timing seeds give different signals, and each corner differs
           from another corner (the timing really varies)
  idle     a signal that never leaves its first value: must FAIL
  swapped  the signal judged against another seed's expected texts: must FAIL
  shape    the signal uses only its CHANNELS bits, on pins that can carry a
           signal, starts with 1,000 idle samples and ends in the idle state

The decoder is sigrok's, at the pinned commit, run by the stand-in
(sw/pemu/sigrok.py). Also checks the names the judge needs, that messages()
is a function of rng alone and JSON-able, that the signal fits MAX_SIGNAL
clocks, and that TASK.md beside hidden.py fits on one page.

Prints one line per check and ends with SELFTEST OK or SELFTEST FAILED
(exit status 0 or 1).
"""
import json
import os
import random
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, HERE)
import rxcommon                              # noqa: E402

SEEDS = ["selftest-1", "selftest-2", "selftest-3"]
PAGE_LINES, PAGE_CHARS = 70, 5200
MAX_SIGNAL = 40_000_000
NEEDED = ["DECODER", "CHANNELS", "ANNOTATION", "SAMPLERATE", "messages", "payload_bits",
          "expected", "stimulus", "CORNERS"]


def verdict(H, samples, want):
    from pemu import sigrok
    samples = samples + [samples[-1]] * int(getattr(H, "TAIL_CLOCKS", 0))
    try:
        res = sigrok.decode(H.DECODER, samples, H.CHANNELS, H.SAMPLERATE,
                            getattr(H, "OPTIONS", {}), tuple(getattr(H, "STACK", ())))
    except Exception as e:
        return False, f"decoder raised {e!r}"
    got = sigrok.texts(res, H.ANNOTATION)
    bad = [d[0] for ss, es, name, kind, d in res
           if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    if got != want:
        k = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
        return False, (f"texts differ at #{k}: got {got[k:k + 2]!r}, want {want[k:k + 2]!r} "
                       f"({len(got)} vs {len(want)} texts)")
    if bad:
        return False, f"{len(bad)} warning/error annotations ({bad[0]})"
    return True, f"{len(got)} texts match"


def main(path):
    path = os.path.abspath(path)
    ok = True

    def say(good, what, why):
        nonlocal ok
        ok &= bool(good)
        print(f"{'ok  ' if good else 'BAD '} {what}: {why}", flush=True)

    try:
        H = rxcommon.load(path, "hidden_selftest")
    except Exception:
        traceback.print_exc()
        print("SELFTEST FAILED (hidden.py does not load)")
        return 1
    missing = [n for n in NEEDED if not hasattr(H, n)]
    if missing:
        print("SELFTEST FAILED (missing: " + ", ".join(missing) + ")")
        return 1
    corners = list(H.CORNERS)
    say(len(corners) >= 2, "corners", f"{corners} (need >= 2)")
    mask = rxcommon.channel_mask(H.CHANNELS)
    say(mask and not mask & ~rxcommon.USABLE_BITS, "signal pins",
        f"bits {sorted(H.CHANNELS.values())} (uio 0-7 = bits 0-7; ui_in 0-3, 7 = bits 16-19, 23)")
    task = os.path.join(os.path.dirname(path), "TASK.md")
    if os.path.exists(task):
        text = open(task).read()
        n = text.count("\n") + 1
        say(n <= PAGE_LINES and len(text) <= PAGE_CHARS, "TASK.md one page",
            f"{n} lines, {len(text)} characters (at most {PAGE_LINES}, {PAGE_CHARS})")
    else:
        say(False, "TASK.md", "missing beside hidden.py")
    wants = {}
    for seed in SEEDS:
        try:
            msgs = H.messages(random.Random(seed))
            again = H.messages(random.Random(seed))
            same_json = json.loads(json.dumps(msgs)) == msgs
            want = list(H.expected(msgs))
            wants[seed] = (msgs, want)
            say(msgs == again and same_json and len(msgs) >= 4 and len(want) > 0
                and all(isinstance(t, str) for t in want)
                and all(int(H.payload_bits(m)) > 0 for m in msgs),
                f"{seed} messages", f"{len(msgs)} messages (JSON round trip "
                f"{'same' if same_json else 'DIFFERS'}), {len(want)} expected texts, "
                f"payload bits {[int(H.payload_bits(m)) for m in msgs][:6]}...")
        except Exception as e:
            traceback.print_exc()
            say(False, f"{seed} messages", repr(e))
    for seed, (msgs, want) in wants.items():
        sigs = {}
        for corner in [None, "again"] + corners:
            name = corner or "random"
            try:
                rng = random.Random(f"{seed}:timing:{name}")
                sig = H.stimulus(msgs, rng, None if corner == "again" else corner)
            except Exception as e:
                traceback.print_exc()
                say(False, f"{seed} signal {name}", f"stimulus raised {e!r}")
                continue
            sigs[name] = sig
            shape = (isinstance(sig, list) and 1000 < len(sig) <= MAX_SIGNAL
                     and len(set(sig[:1000])) == 1 and sig[-1] == sig[0]
                     and not any(v & ~mask for v in set(sig)))
            say(shape, f"{seed} signal {name} shape",
                f"{len(sig)} clocks (at most {MAX_SIGNAL}), only CHANNELS bits, "
                "1,000 idle samples first, ends idle" if shape else
                f"{len(sig) if isinstance(sig, list) else type(sig)} clocks: needs a list, "
                f"<= {MAX_SIGNAL} clocks, only CHANNELS bits, 1,000 equal samples first, "
                "last sample = first")
            if not shape:
                continue
            v, why = verdict(H, sig, want)
            say(v, f"{seed} signal {name} (must PASS)", why)
        if "random" in sigs and "again" in sigs:
            say(sigs["random"] != sigs["again"], f"{seed} varied",
                "two timing seeds give different signals" if sigs["random"] != sigs["again"]
                else "two timing seeds give the SAME signal: timing is not drawn from rng")
        cs = [sigs[c] for c in corners if c in sigs]
        if len(cs) >= 2:
            say(all(cs[i] != cs[j] for i in range(len(cs)) for j in range(i)),
                f"{seed} corners differ", "every corner gives a different signal")
        good = sigs.get("random")
        if not good:
            continue
        v, why = verdict(H, [good[0]] * len(good), want)
        say(not v, f"{seed} idle (must FAIL)", why)
        other = [s for s in wants if s != seed]
        if other and wants[other[0]][1] != want:
            v, why = verdict(H, good, wants[other[0]][1])
            say(not v, f"{seed} swapped (must FAIL)", why)
        elif other:
            say(False, f"{seed} swapped", "another seed gives the same expected texts")
    print("SELFTEST OK" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
