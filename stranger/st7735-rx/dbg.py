"""Debug helper (development tool): run the hand-in on a signal and compare."""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import rxcommon  # noqa
import run_receive  # noqa

d = sys.argv[1]
slow = int(sys.argv[2]) if len(sys.argv) > 2 else 0
items = json.load(open(os.path.join(d, "msgs.json")))
msgs = [it["msg"] for it in items]
samples = run_receive.read_signal(os.path.join(d, "signal.txt"))
A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
b = run_receive.SlowBench(slow) if slow else run_receive.ModelBench()
used = 0xF << 16
got, rep = asyncio.run(rxcommon.run(b, samples, used, A, 12, 10**6, 10**6, 1000))
core = b.core
for i, e in enumerate(core.engines[:2]):
    print("engine", i, "rx_ovf", e.rx_ovf, "rxf", len(e.rxf), "y", e.y, "isr_cnt", e.isr_cnt)
print("problems", rep["problems"]); print("ram1008", core.ram[1008:1024]); print("ram234", core.ram[234:250])
for i, (g, m) in enumerate(zip(got or [], msgs)):
    if g != m:
        print(i, "len got", len(g["params"]), "want", len(m["params"]), "cmd", g["cmd"], m["cmd"])
print(len(got or []), "messages")
