# SPDX-License-Identifier: Apache-2.0
"""Power-on with every flip-flop and SRAM word unknown (X).

Run each test in its own simulation (one test per vvp run), so it starts at
power-on: the netlist's flip-flops start X (the PDK's flip-flop model has
no initial value and no flip-flop in this netlist has an asynchronous
reset), and PEMU_MEMINIT=x sets every SRAM word and SRAM output register X.
Nothing else is initialised. The bench then does what the docs describe:
the clock runs, rst_n is held low for 10 clocks with ui_in[7] low, then
released (test/rtl_bench.py start_clock), and the host sets up and starts
the program over SPI.

From the first clock edge after rst_n rises to the end of the test, the
monitors fail the test on:
  - any X or Z on uo_out[6:0], uio_out or uio_oe, at any time (every value
    change, not only at clock edges);
  - any X or Z in each engine's PC, delay counter, clock-divider counter and
    divider setting, timeout counter or pending-timer state, sampled just
    before every rising clock edge.
MISO (uo_out[7]) is recorded, not failed: the SPI slave's read-ahead of an
unwritten SRAM word puts that word on MISO after the host's last bit
(docs/isa.md, "Memories: write before use").

On the first X the test names its source: it walks back from the X net
through the combinational cells to the flip-flops and SRAM outputs that
feed it and logs which of those hold X (GLX_SOURCE lines). It also logs
how many clocks of reset the pads and enables took to become defined
(GLX_RESET) and, at the end, every named state net still X (GLX_END).

Tests: test_x_prog_<name> loads sw/programs/<name>.pasm into engine 0 with
the default configuration and runs it 3,000 clocks; test_x_scn_<name> runs
protocol scenario <name> (sw/pemu/scenarios.py) whole, its own checks
included.
"""

import json
import os
import re
from collections import Counter

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer, ValueChange
from cocotb.utils import get_sim_time

from pemu.scenarios import SCENARIOS
from rtl_bench import RtlBench

PERIOD_PS = round(float(os.environ.get("PEMU_CLK_NS", "20")) * 1000)
NETLIST = os.environ.get("NETLIST")
PROGRAMS = os.path.join(os.path.dirname(__file__), "..", "sw", "programs")
OUTS = ("uo_out", "uio_out", "uio_oe")
# Engine timing state (named nets kept in the routed netlist)
STATE = [f"u_core.pc{e}" for e in range(3)] + [
    f"u_core.u_e{e}.{s}" for e in range(3)
    for s in ("delay", "divcnt", "clkdiv", "to_cnt", "time_cnt", "timed_out", "stalled")]
OUT_LOG = os.environ.get("GLX_OUT")


def log(dut, tag, obj):
    line = f"{tag} {json.dumps(obj)}"
    dut._log.info(line)
    if OUT_LOG:
        with open(OUT_LOG, "a") as f:
            f.write(line + "\n")


class Nets:
    """Name -> handle for the flattened netlist's nets (escaped names such
    as \\u_core.pc0[3] are scalar wires), or the RTL hierarchy."""

    def __init__(self, top):
        self.top = top
        self.flat = {}
        self.gates = NETLIST is not None and os.environ.get("GATES") == "yes"
        if self.gates:
            for c in top:
                self.flat[c._name.strip("\\ ")] = c

    def bits(self, name):
        """[(bit name, handle)] for every bit of a state vector."""
        if self.gates:
            pat = re.compile(re.escape(name) + r"(\[\d+\])?$")
            return sorted(((k, h) for k, h in self.flat.items() if pat.match(k)),
                          key=lambda kv: (len(kv[0]), kv[0]))
        h = self.top
        try:
            for part in name.split("."):
                h = getattr(h, part)
        except AttributeError:
            return []
        return [(name, h)]


def unknown(v):
    s = str(v)
    return any(ch not in "01" for ch in s)


class Netlist:
    """Driver of every net in the routed netlist, for tracing an X back."""

    OUTPUT_PINS = {"Q", "Q_N", "X", "Y", "Z", "L_HI", "L_LO", "SH"}

    def __init__(self, path):
        self.driver = {}       # net -> (instance, cell, {pin: net})
        text = open(path).read()
        for cell, inst, body in re.findall(r"\n\s*(\S+)\s+(\\?\S+)\s*\((.*?)\);", text, re.S):
            if cell in ("module", "wire", "input", "output", "assign"):
                continue
            pins = {p: n.strip() for p, n in re.findall(r"\.(\w+)\s*\(([^()]*)\)", body)}
            for p, n in pins.items():
                if cell.startswith("RM_IHPSG13") and p == "A_DOUT":
                    for b in re.split(r"[{},]", n):
                        if b.strip():
                            self.driver[self.norm(b)] = (inst.strip("\\ "), cell, pins)
                elif p in self.OUTPUT_PINS:
                    self.driver[self.norm(n)] = (inst.strip("\\ "), cell, pins)

    @staticmethod
    def norm(n):
        return n.strip().lstrip("\\").replace(" ", "")


async def trace_x(dut, nets, netlist, start, limit=400):
    """Walk back from net `start` through combinational cells to the
    flip-flops and SRAM outputs feeding it; log which hold X."""
    seen, frontier, sources = set(), [start], []
    while frontier and len(seen) < limit:
        n = frontier.pop()
        if n in seen:
            continue
        seen.add(n)
        d = netlist.driver.get(n)
        h = nets.flat.get(n)
        val = str(h.value) if h is not None else "?"
        if d is None:
            sources.append(dict(net=n, kind="input or undriven", value=val))
            continue
        inst, cell, pins = d
        if cell.startswith("RM_IHPSG13"):
            sources.append(dict(net=n, kind="SRAM output", cell=inst, value=val))
            continue
        if "dfrbpq" in cell or "dlh" in cell or "dll" in cell:
            dn = Netlist.norm(pins.get("D", ""))
            dh = nets.flat.get(dn)
            sources.append(dict(net=n, kind="flip-flop", cell=inst, type=cell, value=val,
                                d=dn, d_value=str(dh.value) if dh is not None else "?"))
            continue
        for p, m in pins.items():
            if p in Netlist.OUTPUT_PINS:
                continue
            mn = Netlist.norm(m)
            mh = nets.flat.get(mn)
            if mh is not None and unknown(mh.value):
                frontier.append(mn)
    return [s for s in sources if unknown(s["value"])], len(seen)


async def xprop(dut, body, name):
    b = RtlBench(dut)
    nets = Nets(dut.user_project)
    first_x = []
    state = [(n, h) for s in STATE for n, h in nets.bits(s)]
    assert state, "no engine state nets found"

    # Reset: the time at which the pads and enables are first all defined
    # (sampled at each falling edge), and the rising edges after t = 0
    # before it (rst_n is low from t = 0).
    async def reset_watch():
        edges = 0
        for _ in range(12):
            await RisingEdge(dut.clk)
            if get_sim_time("ps") > 0:
                edges += 1
            await FallingEdge(dut.clk)
            if not any(unknown(getattr(dut, o).value) for o in ("uio_out", "uio_oe")) \
                    and not unknown(str(dut.uo_out.value)[1:]):
                log(dut, "GLX_RESET", dict(test=name, ns=get_sim_time("ns"), rising_edges=edges))
                return
        log(dut, "GLX_RESET", dict(test=name, ns=None, rising_edges=edges))

    cocotb.start_soon(reset_watch())
    await b.start_clock()   # rst_n low 10 clocks, then high (rtl_bench.py)
    released = get_sim_time("ns")   # the program starts here, as in test.py

    async def out_watch(o):
        sig = getattr(dut, o)
        while True:
            v = sig.value
            bad = str(v)[1:] if o == "uo_out" else str(v)
            if any(ch not in "01" for ch in bad) and not first_x:
                first_x.append((o, str(v), get_sim_time("ns")))
            await ValueChange(sig)

    miso_x = [0]

    async def state_watch():
        while True:
            await RisingEdge(dut.clk)
            await Timer(PERIOD_PS - 200, unit="ps")
            if str(dut.uo_out.value)[0] not in "01":
                miso_x[0] += 1
            for n, h in state:
                if unknown(h.value) and not first_x:
                    first_x.append((n, str(h.value), get_sim_time("ns")))

    for o in OUTS:
        cocotb.start_soon(out_watch(o))
    cocotb.start_soon(state_watch())

    error = None
    try:
        await body(b)
    except AssertionError as e:   # the scenario's own checks: reported apart
        error = f"{type(e).__name__}: {str(e)[:300]}"
    await b.run(2)

    result = dict(test=name, released_ns=released, end_ns=get_sim_time("ns"),
                  first_x=first_x[0] if first_x else None, miso_x_clocks=miso_x[0],
                  scenario_error=error)
    if first_x and nets.gates and NETLIST:
        sig, _, _ = first_x[0]
        starts = []
        if sig in OUTS:
            starts = [k for k in nets.flat if re.fullmatch(rf"{sig}\[\d\]", k)
                      and unknown(nets.flat[k].value)]
        else:
            starts = [sig]
        nl = Netlist(NETLIST)
        for s in starts[:4]:
            srcs, walked = await trace_x(dut, nets, nl, s)
            log(dut, "GLX_SOURCE", dict(test=name, net=s, walked=walked, sources=srcs[:20]))
    if nets.gates:
        xnets = sorted(k for k, h in nets.flat.items()
                       if k.startswith("u_") and getattr(h, "value", None) is not None
                       and _safe_unknown(h))
        by = Counter(re.sub(r"\[\d+\]$", "", k) for k in xnets)
        result["x_named_nets_at_end"] = dict(sorted(by.items()))
    log(dut, "GLX_END", result)
    assert not first_x, f"X after reset: {first_x[0]}"
    assert error is None, error


def _safe_unknown(h):
    try:
        return unknown(h.value)
    except Exception:
        return False


def _program_test(name):
    async def run(dut):
        from pemu import EngineConfig
        from pemu.scenarios import program

        async def body(b):
            p = program(name)
            await b.setup(0, p, 0, EngineConfig())
            await b.start(1)
            await b.run(3000)
        await xprop(dut, body, f"prog:{name}")

    run.__name__ = run.__qualname__ = f"test_x_prog_{name}"
    return cocotb.test()(run)


def _scenario_test(scenario):
    async def run(dut):
        await xprop(dut, scenario, f"scn:{scenario.__name__}")

    run.__name__ = run.__qualname__ = f"test_x_scn_{scenario.__name__}"
    return cocotb.test()(run)


for _f in sorted(os.listdir(PROGRAMS)):
    if _f.endswith(".pasm"):
        _n = _f[:-5]
        globals()[f"test_x_prog_{_n}"] = _program_test(_n)

for _s in SCENARIOS:
    globals()[f"test_x_scn_{_s.__name__}"] = _scenario_test(_s)
