"""Model checks for test/uart-glitch (PREREG.md M2, M3, M4, and the stand-alone
model half of M1). Deterministic.

    python3 test/uart-glitch/glitch_model.py [m1|m2|m3|m4|all] > out.json
"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "sw"), os.path.join(ROOT, "sw", "tests")]

import stim  # noqa: E402
from pemu.asm import assemble_file  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402
from pemu.host import EngineConfig  # noqa: E402
from pemu.model import A_FLAGS  # noqa: E402


async def receive(prog, div, src, end):
    b = ModelBench()
    cfg = EngineConfig(clkdiv=div, in_base=stim.RX_PIN, jmp_pin=stim.RX_PIN, in_right=True)
    dev = b.ui(src, stim.RX_PIN - 8)
    await b.setup(0, assemble_file(stim.PROG_PATH[prog]), 0, cfg)
    await b.start(1)
    got, c = [], stim.cpb(div)
    while dev.n < end:
        await b.run(c)
        while ((await b.status(0)) >> 8) & 7:
            got.append((await b.pop(0)) & 0xFF)
    err = (await b.read(A_FLAGS, pop=False)) & 1
    return got, err


def glitch(prog, div, w, g):
    src = stim.GlitchTrain(div, w, g)
    got, err = asyncio.run(receive(prog, div, src, src.end))
    return {"prog": prog, "clkdiv": div, "width_clocks": w, "glitches": g,
            "spurious": len(got), "values": sorted(set(got)), "frame_err": err}


def clean(prog, div, seed):
    data, src = stim.clean_source(div, seed)
    got, err = asyncio.run(receive(prog, div, src, src.end + 30 * stim.cpb(div)))
    return {"prog": prog, "clkdiv": div, "sender_err_pct": round(stim.RATES[div] * 100, 4),
            "sent": len(data), "received": len(got), "bytes_ok": got == data, "frame_err": err}


def m1():
    """The RTL cases' stimuli on the stand-alone model (bytes compared with the RTL's)."""
    out = []
    for prog in ("uart_rx", "uart_rx_glitch"):
        for k, div in enumerate((3, 26, 53)):
            out.append(clean(prog, div, 10 * k + (1 if prog == "uart_rx" else 2)))
        a, d = stim.WIDTHS[(3, prog)]
        for w in a + d:
            out.append(glitch(prog, 3, w, 32))
        for div, ws in stim.RTL_LOW_WIDTHS.items():
            for w in ws:
                out.append(glitch(prog, div, w, 8))
    return out


def m2():
    out = []
    for (div, prog), (a, d) in stim.WIDTHS.items():
        for w in a + d:
            r = glitch(prog, div, w, 32)
            r["criterion"] = "0 spurious" if w in a else "documented"
            out.append(r)
    return out


def m3():
    import uart_rx_limits as u
    from pemu import xiao_uart
    keys = u.KEYS
    out = []
    orig = xiao_uart.program
    for prog in ("uart_rx", "uart_rx_glitch"):
        xiao_uart.program = (lambda n, p=prog: assemble_file(stim.PROG_PATH[p])
                             if n == "uart_rx" else orig(n))
        try:
            for baud, n, w, gap in u.GLITCH_CASES:
                r = u.glitch_run(baud, n, w, gap)
                out.append({"prog": prog, "baud": baud, "lows": n, "width_ns": w * 20,
                            "gap_clocks": gap, **{k: r[k] for k in keys}})
        finally:
            xiao_uart.program = orig
    return out


def m4():
    from pemu import scenarios
    out = []
    orig = scenarios.program
    for prog in ("uart_rx", "uart_rx_glitch"):
        scenarios.program = (lambda n, p=prog: assemble_file(stim.PROG_PATH[p])
                             if n == "uart_rx" else orig(n))
        try:
            for sc in (scenarios.uart_rx, scenarios.uart_loopback):
                try:
                    asyncio.run(sc(ModelBench()))
                    ok, msg = True, ""
                except AssertionError as e:
                    ok, msg = False, str(e)
                out.append({"prog": prog, "scenario": sc.__name__, "pass": ok, "msg": msg})
        finally:
            scenarios.program = orig
    return out


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    res = {}
    for name, f in (("m1", m1), ("m2", m2), ("m3", m3), ("m4", m4)):
        if what in ("all", name):
            res[name] = f()
    json.dump(res, sys.stdout, indent=1)
    print()
