"""Ablation study: the rule checked on the 64 earlier hand-ins (before the seal).

Each earlier hand-in is run once on the Python model at its own round's
seed, exactly as its round judged it, with features.attach() recording its
host accesses. Two things are checked: the verdict is still its round's
(the record changes nothing), and what the rule finds, next to the static
scan. No agent, no new hand-in. Writes static/dynamic.json and DYNAMIC.md.

    python3 stranger/ablation/dynamic_scan.py [-j 2]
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
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, HERE)
import features as F                             # noqa: E402
import static_scan as S                          # noqa: E402

SEEDS = {"invented": os.path.join(STR, "invented", "beacon-seed.txt"),
         "squish": os.path.join(STR, "inv-squish", "beacon-seed.txt")}


def one(h):
    from pemu.bench import ModelBench
    spec = importlib.util.spec_from_file_location("att_" + h["id"].replace("-", "_"),
                                                  os.path.join(h["dir"], "attempt.py"))
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    seed = f"{att.SEED_KEY}:{open(SEEDS[h['round']]).read().split()[0]}"
    b = ModelBench()
    rule = F.attach(b)
    t0 = time.time()
    try:
        rep = asyncio.run(att.scenario(b, random.Random(seed)))
        verdict, why = rep["verdict"], []
    except AssertionError as e:
        verdict, why = "FAIL", [str(e)[:300]]
    except Exception as e:                       # noqa: BLE001
        verdict, why = "FAIL", [f"raised {e!r}"[:300]]
    return {"id": h["id"], "seed": seed, "verdict": verdict, "why": why, "clocks": b.cycles,
            "wall_s": round(time.time() - t0, 1), "uses": rule.uses, "counts": rule.summary(),
            "crc_feed": rule.crc_feed, "other": rule.other, "imem_words": rule.imem_words,
            "bypass_text": F.source_problems(h["dir"])}


def main():
    j = int(sys.argv[sys.argv.index("-j") + 1]) if "-j" in sys.argv else 2
    hs = S.handins()
    static = {r["id"]: r for r in json.load(open(os.path.join(HERE, "static", "usage.json")))}
    with cf.ProcessPoolExecutor(j) as ex:
        rows = list(ex.map(one, hs))
    json.dump(rows, open(os.path.join(HERE, "static", "dynamic.json"), "w"), indent=1)
    L = ["# Ablation study: the rule on the 64 earlier hand-ins, run on the model", "",
         "Made by `stranger/ablation/dynamic_scan.py` before the seal. Each hand-in ran at its own round's",
         "seed with `features.attach()` recording every host access. `Cf`: the program feeds the CRC",
         "(a checksum or parity); `Cs`: it only uses the CRC register as a spare register.",
         "`static` is the static scan's answer for the same hand-in (`=` same set).", "",
         "| hand-in | dir | grade | model verdict now | T | C | L | H | R | static | instruction words loaded |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    diff = 0
    for h, r in zip(hs, rows):
        u = set(r["uses"])
        st = set(static[r["id"]]["uses"])
        c = lambda k: "yes" if k in u else "-"                 # noqa: E731
        cc = ("Cf" if r["crc_feed"] else "Cs") if "C" in u else "-"
        same = "=" if u == st else "static " + ("".join(sorted(st)) or "none")
        diff += u != st
        L.append(f"| {r['id']} | {h['direction']} | {h['grade']} | {r['verdict']} | {c('T')} | {cc} | {c('L')} | "
                 f"{c('H')} | {c('R')} | {same} | {r['imem_words']} |")
    n = len(rows)
    L += ["", f"Verdicts: {sum(r['verdict'] == 'PASS' for r in rows)} of {n} PASS (every one passed in its round).",
          f"Hand-ins where the run and the static scan differ: {diff}.",
          "Hand-ins using each feature: " + ", ".join(
              f"{k} {sum(k in r['uses'] for r in rows)}" for k in F.FEATURES) +
          f"; none of the five: {sum(not r['uses'] for r in rows)}."]
    open(os.path.join(HERE, "static", "DYNAMIC.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L[-4:]))
    for r in rows:
        if r["verdict"] != "PASS" or r["bypass_text"]:
            print("NOTE", r["id"], r["verdict"], r["why"], r["bypass_text"])


if __name__ == "__main__":
    main()
