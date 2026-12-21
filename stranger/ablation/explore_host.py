"""Ablation study, EXPLORATORY (not pre-registered; written after the verdicts).

Question it looks at: the hand-ins without packet RAM and DMA pass with a
host that answers at once. What if the host is slower? Each sampled task's
two earlier hand-ins (with the features) and two ablation hand-ins (without)
are run on the Python model at the judged seed, with N idle clocks added
before every host read and write (run_receive.py's --slow, as a bench of
this study). N = 0 is the verdict's bench; 220 is about the SPI port; larger
values stand in for a host with latency. Same judge, same messages.

    python3 stranger/ablation/explore_host.py [-j 2]   -> results/explore-host.{json,md}
"""
import asyncio
import concurrent.futures as cf
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ablation as A                         # noqa: E402
import static_scan as S                      # noqa: E402

PADS = [0, 220, 1000, 5000, 20000]


def one(job):
    kind, hid, d, pad = job
    from pemu.bench import ModelBench

    class PadBench(ModelBench):
        async def write(self, addr, value):
            for _ in range(pad):
                self._cycle()
            await super().write(addr, value)

        async def read(self, addr, pop=True):
            for _ in range(pad):
                self._cycle()
            return await super().read(addr, pop)
    att = A.load(os.path.join(d, "attempt.py"), f"x_{kind}_{hid.replace('-', '_')}_{pad}")
    seed = f"{A.pid_of(hid)}-abl:{A.seed_word()}"
    b = PadBench()
    try:
        rep = asyncio.run(att.scenario(b, random.Random(seed)))
        v, why = rep["verdict"], ""
    except AssertionError as e:
        last = att._J.scenario.last
        v = "FAIL" if (kind == "with" or last.get("judge_verdict", "FAIL") != "PASS") else "PASS"
        why = str(e)[:200]
    except Exception as e:                    # noqa: BLE001
        v, why = "FAIL", f"raised {e!r}"[:200]
    return {"kind": kind, "hid": hid, "pad": pad, "verdict": v, "why": why}


def main():
    j = int(sys.argv[sys.argv.index("-j") + 1]) if "-j" in sys.argv else 2
    old = {h["id"]: h["dir"] for h in S.handins()}
    jobs = []
    for hid in A.sample()["handins"]:
        for pad in PADS:
            jobs.append(("with", hid, old[hid], pad))
            jobs.append(("without", hid, os.path.join(A.HANDINS, hid), pad))
    with cf.ProcessPoolExecutor(j) as ex:
        rows = list(ex.map(one, jobs))
    json.dump(rows, open(os.path.join(A.RESULTS, "explore-host.json"), "w"), indent=1)
    get = {(r["kind"], r["hid"], r["pad"]): r for r in rows}
    L = ["# Exploratory: a slower host, with and without the features", "",
         "Not pre-registered. N idle clocks before every host read and write; model; the judged seed.",
         "`with`: the earlier round's hand-in (uses the features). `without`: the ablation hand-in.", "",
         "| hand-in | dir | " + " | ".join(f"with, N={p}" for p in PADS) + " | " + " | ".join(f"without, N={p}" for p in PADS) + " |",
         "|---|---|" + "---|" * (2 * len(PADS))]
    for hid in A.sample()["handins"]:
        L.append(f"| {hid} | {A.direction(A.pid_of(hid))} | " + " | ".join(
            get[(k, hid, p)]["verdict"].lower() for k in ("with", "without") for p in PADS) + " |")
    L.append("")
    for k in ("with", "without"):
        L.append(f"Passes {k}: " + ", ".join(
            f"N={p}: {sum(get[(k, h, p)]['verdict'] == 'PASS' for h in A.sample()['handins'])} of 20" for p in PADS))
    open(os.path.join(A.RESULTS, "explore-host.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
