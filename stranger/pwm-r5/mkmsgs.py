"""Write test message files for run_handin.py into .tmp/ (my own tests)."""
import json
import random


def w(name, msgs):
    json.dump([{"msg": m, "bits": 14} for m in msgs], open(f".tmp/{name}.json", "w"))


w("a", [{"duty": 37, "cycles": 5}])
w("b", [{"duty": 99, "cycles": 1}, {"duty": 1, "cycles": 1}, {"duty": 99, "cycles": 2},
        {"duty": 1, "cycles": 3}, {"duty": 50, "cycles": 1}])
r = random.Random(1)
w("c", [{"duty": r.randint(1, 99), "cycles": r.randint(1, 100)} for _ in range(10)])
w("d", [{"duty": r.choice([1, 99, 2, 98, 50]), "cycles": 100} for _ in range(16)])
w("e", [{"duty": r.randint(1, 99), "cycles": 1} for _ in range(40)])
w("f", [{"duty": d, "cycles": 1 + d % 3} for d in range(1, 100)])
for s in range(5):
    r = random.Random(100 + s)
    w(f"r{s}", [{"duty": r.randint(1, 99), "cycles": r.choice([1, 2, r.randint(1, 100), 100])}
                for _ in range(r.randint(1, 16))])
