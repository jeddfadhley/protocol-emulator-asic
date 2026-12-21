"""Negative tests. The runner reports a raised ValueError as a problem.
Require our specific firmware error indication on each deliberately bad input.
Run from the repository root, just like the positive tests.
"""

import json
import os
import subprocess
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
SIGNAL = os.path.join(HERE, "bad.txt")
MSGS = os.path.join(HERE, "bad.json")
F0 = [60, 65, 70, 75, 80, 60, 55, 50, 45, 40, 60]
B4 = [60, 65, 60, 65, 70, 65, 70, 65, 60]


def cases():
    yield "isolated flip", [], 250
    yield "reference only", [60], 250
    yield "seven bits", B4[:-1], 250
    yield "too many bits", [60] + [65, 60]*68, 250
    yield "reference", [55]+B4[1:], 250
    yield "transition", B4[:1]+[70]+B4[2:], 250
    yield "snap", F0[:5]+[65]+F0[6:], 250
    yield "no final snap", F0[:-1], 250
    for d in (1, 22, 23, 38, 42, 43, 57, 58, 62, 63, 77, 78, 82, 83, 120, 248, 249):
        yield f"spacing {d}", B4+[d]+F0, 250
    for index, d in enumerate(F0):
        for offset in (-2, 2):
            yield f"symbol {index} offset {offset}", F0[:index]+[d+offset]+F0[index+1:], 250
    yield "short tail", F0, 249
    yield "short tail after two messages", B4+[250]+F0, 249
    yield "cut off", B4, 189


def reject(spacings, tail, idle, slow):
    t = 1
    v = idle << 16
    with open(SIGNAL, "w") as f:
        print(0, format(v, "x"), file=f)
        for d in spacings+[tail]:
            v ^= 1 << 16
            print(t, format(v, "x"), file=f)
            t += d
        print(t, format(v, "x"), file=f)
    with open(MSGS, "w") as f:
        json.dump([dict(msg=[240], bits=8)], f)
    cmd = [sys.executable, "stranger/kit/pio_check.py", "stranger/kit/run_receive.py",
           "squish-rx", SIGNAL, MSGS, "--slow", str(slow)]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
    return ("ValueError('Invalid SQUISH capture')" in result.stdout
            and "PLAIN-PIO RULE: OK" in result.stdout)


if __name__ == "__main__":
    failed = []
    total = 0
    for label, spacings, tail in cases():
        for idle in (0, 1):
            total += 1
            if not reject(spacings, tail, idle, 220 if idle and tail < 250 else 0):
                failed.append((label, idle))
    print(total, "malformed captures tested, missed", failed)
    os.remove(SIGNAL)
    os.remove(MSGS)
    sys.exit(bool(failed))
