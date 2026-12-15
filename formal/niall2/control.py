"""Negative control for the follow-up method: the same prover (prove.py: harness
with every added invariant) on formal/leak/leak_tx.pasm, uart_tx with one data
bit choosing a branch, in uart_tx's configuration. It must NOT pass: the
expected verdict is FAIL (a counterexample to the claim from reset).

    cd formal && NIALL_LADDER=6,12 python3 niall2/control.py --out OUT [--budget-min 30]
Exit status 0 only when the verdict is FAIL."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FORMAL, "niall"))
sys.path.insert(0, HERE)
import gen, jobs                                                # noqa: E402
from pemu import timing as T                                    # noqa: E402

jobs.JOBS["leak_tx"] = jobs.uart_like("leak_tx", x=7)
_load = gen.load


def load(name):
    if name == "leak_tx":
        return T.load_shipped(os.path.join(FORMAL, "leak", "leak_tx.pasm"))
    return _load(name)


gen.load = jobs.load = load
import prove                                                    # noqa: E402

if __name__ == "__main__":
    sys.argv[1:1] = ["leak_tx"]
    prove.main()
    out = sys.argv[sys.argv.index("--out") + 1]
    v = json.load(open(os.path.join(out, "leak_tx.json")))["verdict"]
    print("control:", "caught (FAIL), as it must be" if v == "FAIL" else f"NOT caught: {v}")
    sys.exit(0 if v == "FAIL" else 1)
