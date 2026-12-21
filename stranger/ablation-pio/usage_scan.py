"""Plain-PIO arm, step 1 (before the seal): what the 40 existing hand-ins of
the ten tasks use that the plain-PIO rule bans.

The 20 full-feature hand-ins (invented and SQUISH rounds) and the 20
ablation hand-ins (stranger/ablation/handins/) are each run once on the
Python model at their own round's seed, exactly as that round judged them,
with piorule.attach() recording the host accesses. No agent, no new
hand-in. Checks that the record changes no verdict, and gives the usage
table. Writes static/usage.json and static/USAGE.md.

    python3 stranger/ablation-pio/usage_scan.py [-j 1]
"""
import asyncio
import concurrent.futures as cf
import importlib.util
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
ROOT = os.path.dirname(STR)
ABL = os.path.join(STR, "ablation")
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, ABL)
sys.path.insert(0, HERE)
import piorule as P                              # noqa: E402
import static_scan as S                          # noqa: E402  (read only: where the earlier hand-ins are)

SEEDS = {"invented": os.path.join(STR, "invented", "beacon-seed.txt"),
         "squish": os.path.join(STR, "inv-squish", "beacon-seed.txt"),
         "ablation": os.path.join(ABL, "beacon-seed.txt")}
TASKS = json.load(open(os.path.join(ABL, "sample.json")))["sample"]


def handins():
    out = []
    for h in S.handins():
        if h["protocol"] in TASKS:
            out.append({"id": h["id"], "arm": "full", "round": h["round"], "dir": h["dir"],
                        "direction": h["direction"], "protocol": h["protocol"]})
    for p in TASKS:
        for v in ("claude", "gpt"):
            d = "rx" if p == "squish-rx" else "tx" if p == "squish-tx" else \
                json.load(open(os.path.join(STR, "invented", "draw.json")))["direction"][p]
            out.append({"id": f"{p}-{v}", "arm": "ablation", "round": "ablation", "direction": d, "protocol": p,
                        "dir": os.path.join(ABL, "handins", f"{p}-{v}")})
    return out


def one(h, seed_word=None, key=None):
    from pemu.bench import ModelBench
    spec = importlib.util.spec_from_file_location(f"att_{h['arm']}_" + h["id"].replace("-", "_"),
                                                  os.path.join(h["dir"], "attempt.py"))
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    seed = f"{key or att.SEED_KEY}:{seed_word or open(SEEDS[h['round']]).read().split()[0]}"
    b = ModelBench()
    rule = P.attach(b)
    t0 = time.time()
    try:
        rep = asyncio.run(att.scenario(b, random.Random(seed)))
        verdict, why = rep["verdict"], []
    except AssertionError as e:
        verdict, why = "FAIL", [str(e)[:300]]
    except Exception as e:                       # noqa: BLE001
        verdict, why = "FAIL", [f"raised {e!r}"[:300]]
    return {"id": h["id"], "arm": h["arm"], "direction": h["direction"], "protocol": h["protocol"],
            "seed": seed, "verdict": verdict, "why": why, "clocks": b.cycles,
            "wall_s": round(time.time() - t0, 1), "uses": rule.uses, "counts": rule.summary(),
            "imem_words": rule.imem_words, "sizes": rule.sizes()}


def table(rows, title, intro):
    L = [f"# {title}", "", *intro, "",
         "| hand-in | arm | dir | model verdict | " + " | ".join(P.FEATURES) + " | words per engine | one-block words |",
         "|---|---|---|---|" + "---|" * len(P.FEATURES) + "---|---|"]
    for r in rows:
        u = r["uses"]
        eng = r["sizes"]["engine"]
        L.append(f"| {r['id']} | {r['arm']} | {r['direction']} | {r['verdict']} | "
                 + " | ".join("x" if k in u else "-" for k in P.FEATURES)
                 + f" | {eng.get(0, eng.get('0'))}, {eng.get(1, eng.get('1'))}, {eng.get(2, eng.get('2'))} | {r['sizes']['block']} |")
    L += ["", "Letters: " + "; ".join(f"{k} {P.NAMES[k]}" for k in P.FEATURES) + "."]
    for arm in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == arm]
        L.append(f"- **{arm}** ({len(rs)} hand-ins): PASS {sum(r['verdict'] == 'PASS' for r in rs)}; "
                 f"clean of the rule {sum(not r['uses'] for r in rs)}; using each: "
                 + ", ".join(f"{k} {sum(k in r['uses'] for r in rs)}" for k in P.FEATURES) + ".")
    return L


def main():
    j = int(sys.argv[sys.argv.index("-j") + 1]) if "-j" in sys.argv else 1
    hs = handins()
    with cf.ProcessPoolExecutor(j) as ex:
        rows = list(ex.map(one, hs))
    os.makedirs(os.path.join(HERE, "static"), exist_ok=True)
    json.dump(rows, open(os.path.join(HERE, "static", "usage.json"), "w"), indent=1)
    L = table(rows, "Plain-PIO arm: the rule on the 40 existing hand-ins of the ten tasks",
              ["Made by `stranger/ablation-pio/usage_scan.py` before the seal. Each hand-in ran once on the",
               "model at its own round's seed with `piorule.attach()` recording every host access.",
               "`full`: the invented and SQUISH rounds' hand-ins (every feature available).",
               "`ablation`: the ablation study's hand-ins (the five \"Beyond PIO\" features off).",
               "Words per engine counts distinct instruction-memory addresses written (all pages)."])
    open(os.path.join(HERE, "static", "USAGE.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
