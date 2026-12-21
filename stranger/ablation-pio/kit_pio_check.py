"""Run a runner (run_receive.py or run_tx.py) unchanged, then print what the
plain-PIO rule (pio_rule.py, PLAINPIO.md) found in your hand-in.

    python3 stranger/kit/pio_check.py stranger/kit/run_receive.py <pid> SIGNAL.txt MSGS.json [--slow 220]
    python3 stranger/kit/pio_check.py stranger/kit/run_tx.py <pid> MSGS.json

It records every host write and read the model bench makes during the run
(each still happens, on the same clock) and applies the rule the judge
applies. The judge's verdict needs both: the runner's own result and
"PLAIN-PIO RULE: OK".
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, HERE)
from pemu.bench import ModelBench            # noqa: E402
import pio_rule as F                    # noqa: E402


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    rule = F.Rule()
    w0, r0 = ModelBench.write, ModelBench.read

    async def write(self, addr, value):
        rule.write(addr, value, self.cycles)
        return await w0(self, addr, value)

    async def read(self, addr, pop=True):
        rule.read(addr, self.cycles)
        return await r0(self, addr, pop)
    ModelBench.write, ModelBench.read = write, read      # in this process only
    runner = sys.argv[1]
    sys.argv = sys.argv[1:]
    code = 0
    try:
        runpy.run_path(runner, run_name="__main__")
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (1 if e.code else 0)
    s = rule.sizes()
    print("program words per engine: " + ", ".join(f"engine {e}: {n}" for e, n in s["engine"].items())
          + f"; as one shared block: {s['block']}")
    for e, n in s["engine"].items():
        if n > F.MAX_WORDS:
            rule._hit("Z", f"engine {e} has {n} instruction words (limit {F.MAX_WORDS})")
    if not rule.uses:
        print("PLAIN-PIO RULE: OK (nothing unavailable used in this run)")
    else:
        print("PLAIN-PIO RULE: BROKEN")
        for k, v in sorted(rule.uses.items()):
            print(f"  {k} ({F.NAMES[k]}): {len(v)} use(s)")
            for x in v[:8]:
                print("     ", x)
        code = code or 2
    sys.exit(code)


if __name__ == "__main__":
    main()
