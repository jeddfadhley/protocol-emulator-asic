"""Model checks for test/spacewire (PREREG.md M-TX, M-RX, M-LOOP).
Deterministic.

    python3 test/spacewire/spw_model.py [tx|rx|loop|smoke|all] > out.json
"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "sw")]

import spw_ref as ref  # noqa: E402
import stim  # noqa: E402
from pemu.asm import assemble_file  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402
from pemu.host import EngineConfig  # noqa: E402
from pemu.model import A_DMA0_COUNT  # noqa: E402

TX_CFG = dict(out_base=stim.TX_D, out_count=2, out_right=True, autopull=True, pull_thresh=16)
RX_CFG = dict(in_base=stim.RX_D, jmp_pin=stim.RX_S, in_right=True, autopush=True,
              push_thresh=16, out_right=True)


async def tx_case(b, div, n, seed):
    cs = stim.chars(n, seed)
    words = ref.pack_tx(ref.ds_encode(ref.char_bits(cs)))
    mon = b.monitor(stim.DSMonitor())
    await b.setup(0, assemble_file(stim.TX_PATH), 0, EngineConfig(clkdiv=div, **TX_CFG))
    await b.ram_write(0, words)
    await b.start(1)
    await b.dma_wide(0, 0, len(words))
    await b.run(len(words) * 8 * (div + 1) + 200)
    r = stim.check_tx(cs, mon, div)
    r.update(clkdiv=div, data_chars=n, words=len(words))
    return r


async def rx_case(b, period, jitter, n, seed):
    cs = stim.chars(n, seed)
    bits = ref.char_bits(cs)
    rnd = random.Random(1000 + seed)
    src = stim.DSSource(bits, period, 10 + rnd.random() * period, jitter, seed)
    b.ui(src.d, stim.RX_D - 8)
    b.ui(src.s, stim.RX_S - 8)
    nw = len(bits) // 16 + 1
    await b.setup(0, assemble_file(stim.RX_PATH), 0, EngineConfig(clkdiv=0, **RX_CFG))
    await b.dma_wide(0, 0, nw, rx=True)
    await b.start(1)
    await b.run(20)
    src.go = True
    await b.run(src.end + 50)
    left = await b.read(A_DMA0_COUNT, pop=False)
    got = nw - (left & 0x7FF)
    words = await b.ram_read(0, got) if got else []
    r = stim.check_rx(bits, words)
    r.update(clocks_a_bit=round(period, 4), rate_mbps=round(50 / period, 3), jitter=jitter,
             seed=seed, data_chars=n)
    return r


async def loop_case(b, n, seed, div=stim.LOOP_DIV):
    """Engine 0 sends (spw_tx on pins 8, 9), engine 1 receives (spw_rx with
    in_base 8, jmp_pin 9), in LOOPBACK: the chip talks to itself."""
    cs = stim.chars(n, seed)
    bits = ref.char_bits(cs)
    words = ref.pack_tx(ref.ds_encode(bits))
    nw = len(bits) // 16 + 1
    rx_at = len(words)          # after the TX words (run 1 put it at 512, inside them)
    assert rx_at + nw <= 1024
    await b.setup(0, assemble_file(stim.TX_PATH), 0, EngineConfig(clkdiv=div, **TX_CFG))
    rxcfg = dict(RX_CFG, in_base=stim.TX_D, jmp_pin=stim.TX_D + 1)
    await b.setup(1, assemble_file(stim.RX_PATH), 0, EngineConfig(clkdiv=0, **rxcfg))
    await b.ram_write(0, words)
    await b.dma_wide(1, rx_at, nw, rx=True)
    await b.start(3, loopback=True)
    await b.run(20)
    await b.dma_wide(0, 0, len(words))
    await b.run(len(words) * 8 * (div + 1) + 200)
    left = await b.banked(1, lambda: b.read(A_DMA0_COUNT + 2, pop=False))
    got = nw - (left & 0x7FF)
    rw = await b.ram_read(rx_at, got) if got else []
    r = stim.check_rx(bits, rw)
    r.update(tx_clkdiv=div, rate_mbps=round(50 / (div + 1), 3), data_chars=n)
    return r


def run(coro_fn, *a):
    return asyncio.run(coro_fn(ModelBench(), *a))


def tx():
    return [run(tx_case, d, stim.TX_MODEL_N[d], 10 + d) for d in stim.TX_DIVS]


def rx():
    out = []
    for t in stim.RX_T + stim.RX_T_ERR:
        for j in stim.RX_JITTER:
            for s in stim.RX_SEEDS:
                out.append(run(rx_case, t, j, stim.RX_MODEL_N, s))
    return out


def loop():
    return [run(loop_case, stim.LOOP_N["model"], 7)]


def smoke():
    """Not counted: harness check at 2 Mb/s, 8 characters."""
    return [run(tx_case, 24, 8, 99), run(rx_case, 25.0, 0.0, 8, 99), run(loop_case, 8, 99)]


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    res = {}
    for name, f in (("smoke", smoke), ("tx", tx), ("rx", rx), ("loop", loop)):
        if what == name or (what == "all" and name != "smoke"):
            res[name] = f()
    json.dump(res, sys.stdout, indent=1)
    print()
