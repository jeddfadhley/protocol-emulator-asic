# SPDX-License-Identifier: Apache-2.0
"""Stranger test, rule 8: rerun a passing attempt on the RTL (or the
gate-level netlist).

    cd test && make COCOTB_TEST_MODULES=test_stranger_rtl STRANGER=cec [SIM=verilator] [GATES=yes]
    python3 test/stranger_rtl.py ...      # the driver: many attempts, one table

The attempt (stranger/<proto>/attempt.py, or STRANGER_DIR/<proto>/attempt.py)
runs unchanged, with the judge's random generator and seed (judge.py
beacon_for), on the full chip (tb.v): every host access goes over the SPI
port, bit by bit, as on the board. Its pins are recorded every clock
(sigrok.Trace, as the judge does) and:

  1. Lockstep with the reference model (RTL only). The Python model
     (sw/pemu/model.py) is clocked alongside the RTL, fed every clock with
     the same pins (ui_in, uio_in) and the same host bus operation the RTL's
     SPI slave hands its core (bus_we/re/pre/rc/addr/wdata, read from the
     RTL). Every clock the RTL's pins (uo_out[6:0], uio_out, uio_oe) must
     equal the model's, except raw data on a GPIO just released. On every
     host read the RTL's read data must
     equal the model's. The model has no SPI slave, so this is the core
     compared under the exact host traffic the chip saw; the SPI slave
     itself is checked by the verdict below (a wrong load or a lost word
     changes the pins).
  2. The verdict: the stand-in sigrok decoder (sw/pemu/sigrok.py) decodes
     the RTL's trace by judge.py's rule (texts of the annotation class equal
     the expected list exactly, no warning or error annotations).
  3. Gate level (GATES=yes): no model (the core's bus is not visible in the
     netlist); the trace is compared clock for clock with the RTL trace of
     the same attempt (STRANGER_OUT/<proto>.rtl.trace.gz, if present), and
     the decoder gives its verdict.

The host is slower over SPI (one register write is about 220 clocks, against
1 in the judge's model bench), so the trace is not the judge's trace clock
for clock: the protocol frames are the same, the gaps between them can
differ. That is why the model is replayed with the RTL's own bus traffic.

An attempt that wants the reset strap (pins 8-14 high from clock 0) calls
`await bench.reset(strap=1)` before its first clock, as on the model bench;
the RTL and the lockstep model are then both reset with the strap
(docs/programming.md, "Test bench"). Attempts written before the call
existed never make it, so their results do not change.

STRANGER_STRAP=1 makes that call from the bench, before the attempt starts,
for an attempt that could not make it (Round 5's spi and wiegand hand-ins:
stranger/ROUND5-STRAP-FOLLOWUP-PREREG.md). The result records `strap` and the
pins at clock 0.

STRANGER_SELFTEST=<clock> flips one of the model's pins at that clock, to
show the lockstep catches it (the test must then fail).

STRANGER_CAP=<clocks> stops the run after that many clocks (0: no cap) and
then requires the decoded texts to be a prefix of the expected list, minus
the frame cut by the cap; the result records the cap. The results go to
STRANGER_OUT/<proto>.<rtl|gl>.json.
"""

import gzip
import importlib.util
import json
import os
import random
import sys
import time

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer

from pemu import sigrok
from pemu.model import Core
from pemu.periph import resolve
from rtl_bench import HOST_MASK, RtlBench, fill_srams, step_gpio

HERE = os.path.dirname(os.path.abspath(__file__))
STRANGER = os.path.join(HERE, "..", "stranger")


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Capped(Exception):
    """The run reached STRANGER_CAP clocks."""


class StrangerBench(RtlBench):
    """RtlBench plus, every clock, the reference model in lockstep (RTL only)
    and a clock cap."""

    def __init__(self, dut, lockstep, cap):
        super().__init__(dut)
        self.lockstep = lockstep
        self.cap = cap
        self.model = Core() if lockstep else None
        self.mismatch = None    # first difference: (clock, text)
        self.compared = 0       # clocks compared with the model
        self.reads = 0          # host reads whose data was compared
        self.selftest = int(os.environ.get("STRANGER_SELFTEST", "-1") or -1)
        if lockstep:
            u = dut.user_project
            self.sig = (u.bus_we, u.bus_re, u.bus_pre, u.bus_rc, u.bus_addr, u.bus_wdata,
                        u.bus_rdata)

    async def start_clock(self, strap=0):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 20, unit="ns").start())
        d.ena.value = 1
        d.ui_in.value = self.spi_bits | (1 << 7 if strap else 0)
        d.uio_in.value = 0xFF
        d.rst_n.value = 0
        words = fill_srams(d)   # PEMU_MEMINIT (default zero); the model gets the same
        if self.model is not None:
            if words is None:
                raise ValueError("lockstep needs PEMU_MEMINIT zero or random:<seed>")
            self.model.imem = [list(words[f"u_core.u_imem{e}"])
                               for e in range(len(self.model.imem))]
            self.model.ram = list(words["u_core.u_pram"])
            if strap:
                self.model.reset(strap=1)
        await ClockCycles(d.clk, 10)
        d.rst_n.value = 1
        if strap:
            await ClockCycles(d.clk, 2)   # as RtlBench.start_clock
            d.ui_in.value = self.spi_bits
        cocotb.start_soon(self._pins())

    async def reset(self, strap=0):
        """RtlBench.reset (a strapped reset requested by the program's test
        before clock 0), with the lockstep model reset the same way."""
        await super().reset(strap)
        if self.model is not None:
            self.model.reset(strap=strap)

    async def _pins(self):
        """RtlBench._pins plus the model: at each falling edge, compare the
        RTL's pins with the model's (both after the same number of clocks),
        then give the model the inputs the next rising edge acts on."""
        d = self.dut
        m = self.model
        released = 0
        while True:
            await FallingEdge(d.clk)
            if self.held:   # in a bench.reset(): no clock of the run
                continue
            pin_out, pin_oe, _ = self.outputs(miso=False)
            if m is not None and self.cycles == self.selftest:
                m.pin_out ^= 1 << 12    # STRANGER_SELFTEST: the check must catch this
            if m is not None and self.mismatch is None:
                # Only the raw pad data on this release edge may differ.
                if ((pin_out ^ m.pin_out) & 0x7FFF & ~released) or ((pin_oe ^ m.pin_oe) & 0xFF):
                    self.mismatch = (self.cycles, f"pins: RTL out {pin_out:#06x} oe {pin_oe:#04x}, "
                                                  f"model out {m.pin_out & 0x7FFF:#06x} oe {m.pin_oe & 0xFF:#04x}")
            if m is not None and self.mismatch is None:
                # The SPI slave's SCK samples (pe_spi.v sck_s) are falling-edge
                # flops, and bus_pre/bus_re decode them: read at the falling
                # edge itself, they still show the previous clock's strobe,
                # which the rising edge just gone has already acted on. Let
                # the falling edge settle first (as test_gl_programs.py does),
                # so the bus operation given to the model is the one the next
                # rising edge acts on, and bus_rdata is the word the SPI slave
                # loads at that edge. Pins are sampled above, before the settle.
                await Timer(1, "ps")
                we, re, pre, rc, addr, wdata, rdata = (int(s.value) for s in self.sig)
            wires, uio, ui = resolve(pin_out, pin_oe, self.dev_low, self.ui_drive,
                                     self.dev_high, self.pulldown)
            self.wires = wires
            low, high = step_gpio(self.gpio_devs, wires)   # int or (low, high), as ModelBench
            drive = self.ui_drive
            for dev, b in self.ui_devs:
                drive = (drive & ~(1 << b)) | (dev.step(wires) << b)
            for dev in self.monitors:
                dev.step(wires)
            ui_val = (ui & ~HOST_MASK) | self.spi_bits
            d.uio_in.value = uio
            d.ui_in.value = ui_val
            if m is not None and self.mismatch is None:
                previous_oe = m.pin_oe
                got = m.clock(ui_val, uio, we=we, re=re, addr=addr, wdata=wdata, rc=rc, pre=pre)
                released = previous_oe & ~m.pin_oe & 0xFF
                self.compared += 1
                if re and not (addr == 0x69 and got is None):
                    self.reads += 1
                    if got != rdata:
                        self.mismatch = (self.cycles, f"read {addr:#04x}: RTL {rdata:#06x}, "
                                                      f"model {got:#06x}")
            self.dev_low, self.dev_high, self.ui_drive = low & 0xFF, high & 0xFF, drive & 0xFF
            self.cycles += 1

    # The scenario notices the cap at its next wait or host access.
    async def _check(self):
        if self.cap and self.cycles >= self.cap:
            raise Capped()

    async def run(self, n):
        while n > 0:
            k = min(n, 10_000)
            await ClockCycles(self.dut.clk, k, rising=False)
            n -= k
            await self._check()

    async def run_until(self, cond, limit=1_000_000):
        for _ in range(limit):
            if cond():
                return
            await FallingEdge(self.dut.clk)
            await self._check()
        raise TimeoutError("condition not met")

    async def transfer(self, tx):
        await self._check()
        return await super().transfer(tx)


def _write_trace(path, samples):
    """Run-length encoded: one 'value count' line per run (hex value)."""
    with gzip.open(path, "wt") as f:
        prev, n = None, 0
        for v in samples:
            if v == prev:
                n += 1
                continue
            if prev is not None:
                f.write(f"{prev:x} {n}\n")
            prev, n = v, 1
        if prev is not None:
            f.write(f"{prev:x} {n}\n")


def _read_trace(path):
    out = []
    with gzip.open(path, "rt") as f:
        for ln in f:
            v, n = ln.split()
            out.extend([int(v, 16)] * int(n))
    return out


@cocotb.test()
async def test_stranger(dut):
    proto = os.environ["STRANGER"]
    pdir = os.environ.get("STRANGER_DIR") or STRANGER
    outdir = os.environ.get("STRANGER_OUT") or os.path.join(HERE, "stranger_out")
    os.makedirs(outdir, exist_ok=True)
    gates = os.environ.get("GATES") == "yes"
    cap = int(os.environ.get("STRANGER_CAP", "0") or 0)
    level = "gl" if gates else "rtl"

    # STRANGER_JUDGE: the judge of the attempt's own round, checked out at
    # that round's commit by stranger_rtl.py (round 4: R4_REF)
    judge_path = os.environ.get("STRANGER_JUDGE") or os.path.join(STRANGER, "judge.py")
    dut._log.info(f"judge: {judge_path}")
    judge = _load(judge_path, "stranger_judge")
    att = _load(os.path.join(pdir, proto, "attempt.py"), f"attempt_{proto}")
    beacon = judge.beacon_for(proto)
    rng = random.Random(f"{proto}:{beacon}")

    b = StrangerBench(dut, lockstep=not gates, cap=cap)
    tr = b.monitor(sigrok.Trace(b))
    await b.start_clock()
    # STRANGER_STRAP=1 (stranger/ROUND5-STRAP-FOLLOWUP-PREREG.md): the bench
    # itself makes the documented call bench.reset(strap=1) before clock 0,
    # for a hand-in that asked for the strap only through the model bench's
    # internals (bench.core.reset(strap=1)). RTL and lockstep model are both
    # reset with the strap. Default 0: nothing changes.
    strap = int(os.environ.get("STRANGER_STRAP", "0") or 0)
    if strap:
        await b.reset(strap=1)
    t0 = time.time()
    capped, crashed = False, None
    want_full = None
    try:
        want_full = list(await att.scenario(b, rng))
    except Capped:
        capped = True
    except Exception as e:   # noqa: BLE001 - recorded as a FAIL
        crashed = repr(e)
    wall = time.time() - t0
    if want_full is None and capped:
        # The scenario was cut short: its expected list is what an uncapped
        # run returns, taken from this attempt's uncapped RTL result if there
        # is one, else by rerunning the scenario on the model bench (no pins
        # recorded) with a fresh generator, which returns the same list.
        ref = os.path.join(outdir, f"{proto}.rtl.json")
        prev = json.load(open(ref)) if os.path.exists(ref) else {}
        if prev.get("want") is not None and not prev.get("capped") and prev["seed"] == f"{proto}:{beacon}":
            want_full = prev["want"]
        else:
            from pemu.bench import ModelBench
            want_full = list(await att.scenario(ModelBench(), random.Random(f"{proto}:{beacon}")))

    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE,
                        getattr(att, "OPTIONS", {}), getattr(att, "STACK", ()))
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [(ss, d[0], d[1][0]) for ss, es, name, kind, d in res
           if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    want = want_full or []
    if capped:
        # the last decoded frame may be the one the cap cut
        decoded_ok = got == want[:len(got)] and not bad
        if not decoded_ok and got[:-1] == want[:len(got) - 1]:
            decoded_ok, got = not bad, got[:-1]
    else:
        decoded_ok = got == want and not bad and crashed is None

    # STRANGER_EXPORT=<dir>: also write this trace as a sigrok session file
    # with a one-entry manifest, as judge.py --export does for the model
    # trace, so `python -m pemu.sigrok_cli compare <dir>/manifest.json` can
    # judge the RTL trace with the real sigrok-cli (stranger/RTL-SPI-ALL.md).
    export = os.environ.get("STRANGER_EXPORT")
    if export:
        from pemu import sigrok_cli
        os.makedirs(export, exist_ok=True)
        call = {"pd": att.DECODER, "trace": tr.samples, "channels": att.CHANNELS,
                "samplerate": att.SAMPLERATE, "options": getattr(att, "OPTIONS", {}),
                "stack": list(getattr(att, "STACK", ())), "_results": res,
                "used": [f"*={att.ANNOTATION}"]}
        # a scenario that raised gets an expected text no decoder emits (judge.py)
        exp_want = want if crashed is None and not capped else [f"<{proto}: {crashed or 'capped'}>"]
        entry = sigrok_cli.save_call(export, proto, call, {
            "check": proto, "want": exp_want, "annotation": att.ANNOTATION,
            "standin_verdict": "PASS" if decoded_ok else "FAIL"})
        with open(os.path.join(export, "manifest.json"), "w") as f:
            json.dump({"kind": "stranger", "level": level, **sigrok_cli.standin_version(),
                       "entries": [entry]}, f, indent=1)

    # the trace: written for RTL, compared for gate level
    trace_file = os.path.join(outdir, f"{proto}.{level}.trace.gz")
    _write_trace(trace_file, tr.samples)
    vs_rtl = None
    if gates:
        ref = os.path.join(outdir, f"{proto}.rtl.trace.gz")
        if os.path.exists(ref):
            rt = _read_trace(ref)
            n = min(len(rt), len(tr.samples))
            diff = next((i for i in range(n) if rt[i] != tr.samples[i]), None)
            vs_rtl = {"clocks_compared": n, "rtl_clocks": len(rt),
                      "first_difference": diff,
                      "match": diff is None and (capped or len(rt) == len(tr.samples))}

    out = {
        "protocol": proto, "level": level, "dir": os.path.relpath(pdir, os.path.join(HERE, "..")),
        "seed": f"{proto}:{beacon}", "clocks": b.cycles, "wall_s": round(wall, 1),
        "sim": os.environ.get("SIM", "icarus"), "cap": cap or None, "capped": capped,
        "crashed": crashed,
        "strap": strap, "pins_at_clock0": f"{tr.samples[0] & 0xFFFF:#06x}" if tr.samples else None,
        "expected": len(want), "decoded": len(got), "warnings": len(bad),
        "verdict": "PASS" if decoded_ok else "FAIL",
        "lockstep": None if gates else {
            "clocks_compared": b.compared, "reads_compared": b.reads,
            "match": b.mismatch is None,
            "first_mismatch": b.mismatch and {"clock": b.mismatch[0], "what": b.mismatch[1]}},
        "vs_rtl": vs_rtl,
        "want": want if not capped else None,
    }
    with open(os.path.join(outdir, f"{proto}.{level}.json"), "w") as f:
        json.dump(out, f, indent=1)
    dut._log.info("stranger %s", json.dumps({k: v for k, v in out.items() if k != "want"}))
    if not decoded_ok:
        dut._log.error("expected %s", want[:20])
        dut._log.error("decoded  %s", got[:20])
        if bad:
            dut._log.error("problems %s", bad[:10])
    assert crashed is None, f"{proto}: scenario raised {crashed}"
    assert b.mismatch is None, f"{proto}: RTL differs from the model at clock {b.mismatch[0]}: {b.mismatch[1]}"
    assert vs_rtl is None or vs_rtl["match"], f"{proto}: gate level differs from RTL: {vs_rtl}"
    assert decoded_ok, f"{proto}: the decoder's verdict on the {level} trace is FAIL"
