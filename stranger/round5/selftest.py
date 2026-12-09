"""Round 5: prove a hidden test has teeth before any firmware exists.

    python3 selftest.py path/to/hidden.py        # from anywhere

For each of three fixed seeds it draws the hidden test's messages and checks:

  good     H.synth(msgs), the examiner's known-good waveform: must PASS
  broken   every H.BROKEN waveform (at least two): each must FAIL
  idle     a trace that never leaves the good waveform's first value: must FAIL
  swapped  the good waveform judged against another seed's expected texts:
           must FAIL (the expected texts depend on the messages)

PASS means what the final judge means (stranger/judge.py and r5common.py):
the decoder's texts of ANNOTATION equal H.expected(msgs) exactly, no
annotation named warning or error, and H.limits(samples, msgs) is empty.
The decoder is sigrok's, at the pinned commit, run by the stand-in
(sw/pemu/sigrok.py). Also checks the names the judge needs, that messages()
is a function of rng alone, that the waveforms fit MAX_CLOCKS, and that
TASK.md beside hidden.py fits on one page.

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
import r5common                              # noqa: E402

SEEDS = ["selftest-1", "selftest-2", "selftest-3"]
PAGE_LINES, PAGE_CHARS = 70, 5200
NEEDED = ["DECODER", "CHANNELS", "ANNOTATION", "SAMPLERATE", "MAX_CLOCKS", "messages",
          "payload_bits", "expected", "limits", "synth", "BROKEN"]


def verdict(H, samples, want, msgs):
    from pemu import sigrok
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
    lim = list(H.limits(samples, msgs))
    if lim:
        return False, "limits: " + "; ".join(lim[:3])
    return True, f"{len(got)} texts match, limits met"


def main(path):
    path = os.path.abspath(path)
    ok, lines = True, []

    def say(good, what, why):
        nonlocal ok
        ok &= good
        lines.append(f"{'ok  ' if good else 'BAD '} {what}: {why}")
        print(lines[-1], flush=True)

    try:
        H = r5common.load(path, "hidden_selftest")
    except Exception:
        traceback.print_exc()
        print("SELFTEST FAILED (hidden.py does not load)")
        return 1
    missing = [n for n in NEEDED if not hasattr(H, n)]
    if missing:
        print("SELFTEST FAILED (missing: " + ", ".join(missing) + ")")
        return 1
    say(len(H.BROKEN) >= 2, "broken controls", f"{len(H.BROKEN)} defined (need >= 2)")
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
            json.dumps(msgs)
            want = list(H.expected(msgs))
            wants[seed] = (msgs, want)
            say(msgs == again and len(want) > 0 and all(isinstance(t, str) for t in want)
                and all(int(H.payload_bits(m)) > 0 for m in msgs),
                f"{seed} messages", f"{len(msgs)} messages, {len(want)} expected texts, "
                f"payload bits {[int(H.payload_bits(m)) for m in msgs][:6]}...")
        except Exception as e:
            traceback.print_exc()
            say(False, f"{seed} messages", repr(e))
    for seed, (msgs, want) in wants.items():
        try:
            good = list(H.synth(msgs))
        except Exception as e:
            traceback.print_exc()
            say(False, f"{seed} good", f"synth raised {e!r}")
            continue
        say(len(good) <= H.MAX_CLOCKS, f"{seed} good length",
            f"{len(good)} clocks (MAX_CLOCKS {H.MAX_CLOCKS})")
        v, why = verdict(H, good, want, msgs)
        say(v, f"{seed} good (must PASS)", why)
        for name, f in sorted(H.BROKEN.items()):
            try:
                bad = list(f(msgs))
                v, why = verdict(H, bad, want, msgs)
            except Exception as e:
                traceback.print_exc()
                say(False, f"{seed} broken {name} (must FAIL)", f"the control itself raised {e!r}")
                continue
            say(not v, f"{seed} broken {name} (must FAIL)", why)
        v, why = verdict(H, [good[0]] * len(good), want, msgs) if good else (False, "empty")
        say(not v, f"{seed} idle (must FAIL)", why)
        other = [s for s in wants if s != seed]
        if other:
            o_msgs, o_want = wants[other[0]]
            if o_want != want:
                v, why = verdict(H, good, o_want, msgs)
                say(not v, f"{seed} swapped (must FAIL)", why)
    print("SELFTEST OK" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
