import sys, os, random, asyncio, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, os.path.join(HERE, ".."))
import judge
fails = 0
for s in range(int(sys.argv[1])):
    judge.beacon_for = lambda p, s=s: f"seed{s}"
    if not judge.judge("jitter"):
        fails += 1
print("fails", fails)
