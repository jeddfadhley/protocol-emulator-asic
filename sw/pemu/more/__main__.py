"""python3 -m pemu.more <module> [<module> ...]: run those modules'
scenarios on the Python model and print the clocks each took."""

import asyncio
import importlib
import sys

from ..bench import ModelBench

failed = 0
for name in sys.argv[1:]:
    mod = importlib.import_module(f"pemu.more.{name}")
    for s in mod.SCENARIOS:
        b = ModelBench()
        try:
            asyncio.run(s(b))
            print(f"PASS {name}.{s.__name__}  ({b.cycles} clocks)")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL {name}.{s.__name__}: {type(e).__name__}: {e}")
sys.exit(1 if failed else 0)
