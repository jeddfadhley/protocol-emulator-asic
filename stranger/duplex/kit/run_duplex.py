"""DUPLEX round, programmer's runner: run your hand-in on the model against
a peer device that YOU write.

    python3 stranger/kit/run_duplex.py <task> PEER.py TEST.json [--slow N] [--trace OUT.txt]

<task> is your folder under stranger/ (it ends in -ask or -answer). There is
no reference device, decoder or judge here: PEER.py is your own model of the
device on the other end, written from TASK.md. It defines

    def make_peer(test):    # test = the parsed TEST.json
        return peer

where peer has step(wires) -> mask (called once per clock with the pin
levels of that clock, bit k = uio[k] = wire k; returns the pins it pulls low
from the next clock on; the pins have pull-ups, so a pin nobody drives or
pulls reads 1), and optionally idle_low (pins held low from clock 0),
start() (called when setup() returns) and done. See stranger/kit/dxcommon.py.

TEST.json, task -ask (the chip asks):
    {"msgs": [{"msg": <one message, as TASK.md defines it>, "bits": <its payload bits>}, ...], ...}
  The runner calls setup(bench), then send(bench, msg) per message and
  prints each outcome send() returned, then finish(bench) if you define it,
  then runs 100,000 idle clocks.
TEST.json, task -answer (the chip answers):
    {"clocks": <how long your peer talks, in clocks, from the end of setup()>,
     "bits": [<payload bits of each request your peer sends, repeats too>], ...}
  The runner calls setup(bench), starts your peer, and calls
  receive(bench, {"clocks": n, "requests": k}); it prints what receive()
  returned.
You may keep anything else you like in TEST.json (your peer gets all of it).

The runner applies the same host rule as the final judge (TASK.md, "Host")
and prints the counts and any rule broken. --slow N adds N idle clocks
before every host read and write, to stand in for the chip's SPI host port
(about 220 clocks per access; the model's takes 1 to 3); the final judging
reruns your hand-in on the RTL over SPI: try --slow 220.
--trace writes every change of the pins, one line "<clock> <value in hex>"
(bits 0-7 uio, 8-14 uo_out[0..6]), from clock 0. Nothing here decodes the
protocol or checks the reply deadline: that is up to you.
"""
import argparse
import asyncio
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, HERE)
import dxcommon as DX                        # noqa: E402
from pemu.bench import ModelBench            # noqa: E402


class SlowBench(ModelBench):
    def __init__(self, pad):
        super().__init__()
        self.pad = pad

    async def write(self, addr, value):
        for _ in range(self.pad):
            self._cycle()
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        for _ in range(self.pad):
            self._cycle()
        return await super().read(addr, pop)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task")
    ap.add_argument("peer")
    ap.add_argument("test")
    ap.add_argument("--slow", type=int, default=0)
    ap.add_argument("--trace")
    a = ap.parse_args()
    test = json.load(open(a.test))
    A = load(os.path.join(TOP, "stranger", a.task, "handin.py"), "handin")
    peer = load(a.peer, "peer").make_peer(test)
    b = SlowBench(a.slow) if a.slow else ModelBench()
    rec = b.monitor(DX.Recorder())
    if a.task.endswith("-ask"):
        msgs = [it["msg"] for it in test["msgs"]]
        out, rep = asyncio.run(DX.run_ask(b, peer, A, msgs, [it["bits"] for it in test["msgs"]]))
        for k, o in enumerate(out):
            print(f"send #{k} returned: {json.dumps(o)}")
        for name, w, wl, r, rl in rep["host_words"]:
            print(f"{name}: {w} host writes (limit {wl}), {r} host reads (limit {rl})")
    elif a.task.endswith("-answer"):
        info = {"clocks": int(test["clocks"]), "requests": len(test["bits"])}
        got, rep = asyncio.run(DX.run_answer(b, peer, A, info, test["bits"]))
        print("receive() returned:", json.dumps(got))
        print(f"host reads {rep['reads']} (limit {rep['read_limit']}), "
              f"writes {rep['writes']} (limit {rep['write_limit']})")
    else:
        sys.exit("the task folder must end in -ask or -answer")
    print(f"{b.cycles} clocks; setup() returned at clock {rep['setup_end']} (the judged capture starts there)"
          + (f"; host accesses slowed by {a.slow} clocks" if a.slow else ""))
    if a.trace:
        last = None
        with open(a.trace, "w") as f:
            for n, v in enumerate(rec.samples):
                if v != last:
                    f.write(f"{n} {v:04x}\n")
                    last = v
        print("trace:", a.trace)
    print("host rule: " + ("OK" if not rep["problems"] else "BROKEN: " + "; ".join(rep["problems"])))
    return 0 if not rep["problems"] else 1


if __name__ == "__main__":
    sys.exit(main())
