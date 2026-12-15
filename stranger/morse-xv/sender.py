"""Generate reproducible test files for stranger/kit/run_receive.py."""

import json
import random
import sys
from pathlib import Path

CODES = dict(zip(
    "ABCDEÉFGHIJKLMNOPQRSTUVWXYZ1234567890.,:?'-/()\"=+@",
    """.- -... -.-. -.. . ..-.. ..-. --. .... .. .--- -.- .-.. -- -.
       --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..
       .---- ..--- ...-- ....- ..... -.... --... ---.. ----. -----
       .-.-.- --..-- ---... ..--.. .----. -....- -..-. -.--. -.--.-
       .-..-. -...- .-.-. .--.-.""".split()
))
assert len(CODES) == len(set(CODES.values())) == 50

# WPM, weighting, jitter (None means independent random jitter), extra idle units
CASES = {
    "fast": (21, 0.1, -0.05, 0),
    "slow": (19, -0.1, 0.05, 7),
    "mixed": (20.35, -0.062, None, 3.5),
    "nominal": (20, 0, 0, 0),
}


def generate(case, seed, extra=""):
    rng = random.Random(seed)
    alphabet = list(CODES)
    alphabet.extend(extra)
    rng.shuffle(alphabet)
    sizes = [1, 12, 2, 3, 4, 5, 6, 7, 8, 2]
    sizes[-1] += len(extra)
    rng.shuffle(sizes)
    assert sum(sizes) == len(alphabet)
    words = ["".join(alphabet.pop() for _ in range(n)) for n in sizes]
    return words, signal(words, rng, *CASES[case])


def signal(words, rng, wpm, weight, jitter, idle):
    unit = 600000 / wpm
    clock = 1000 + round(idle * unit)
    changes = [(0, 0)]
    for word in [["-.-.-"], *[[CODES[c] for c in w] for w in words], ["...-.-"]]:
        for i, code in enumerate(word):
            for k, mark in enumerate(code):
                space = 1 if k < len(code) - 1 else 3 if i < len(word) - 1 else 7
                for value, duration in [(1 << 16, (1 if mark == "." else 3) + weight),
                                        (0, space - weight)]:
                    changes.append((clock, value))
                    j = rng.uniform(-0.05, 0.05) if jitter is None else jitter
                    clock += round(duration * unit * (1 + j))
    changes.append((clock, 0))
    return changes


if __name__ == "__main__":
    case = sys.argv[1]
    words, changes = generate(case, int(sys.argv[2]), *sys.argv[3:])
    base = Path(__file__).parent / case
    base.with_suffix(".txt").write_text("".join(f"{t} {v:x}\n" for t, v in changes))
    base.with_suffix(".json").write_text(json.dumps(
        [{"msg": w, "bits": 6 * len(w)} for w in words]) + "\n")
    print(words, changes[-1][0])
