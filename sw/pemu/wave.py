"""ASCII waveforms of PEMU pins, for expect tests and quick looks.

A `Probe` records the pins once per clock, in both halves of the clock
(before and after the falling edge, so `mov pins, x late` shows up). It is a
`ModelBench` monitor, or it can be fed by hand (`Probe.sample`). `render`
draws chosen signals over a window of clocks with a clock ruler, plus the
exact run lengths in clocks. `from_vcd` reads the same signals from an RTL
VCD (or FST, through `fst2vcd`) so a cocotb run can be drawn the same way.

Signals are (name, getter) pairs. A getter takes a `Sample` and returns
0, 1 or None (released: the chip is not driving the pin). Helpers:
`pad(pin)` the level on the wire (devices and pull-ups included),
`drive(pin)` what the chip drives (None while PIN_OE is 0), `oe(pin)`.

Drawing, one column per clock (or per `scale` clocks, or per half clock):

    clock   0         10        20
            |.........|.........|....
    TX      ______             ______
                  |___________|

The upper row has `_` while the signal is 1, the lower row `_` while it is
0 and `|` in the column where it changes. A released pin is `-` in the
lower row.
"""

import os
import shutil
import subprocess
from dataclasses import dataclass, field

from .periph import resolve


@dataclass
class Sample:
    clock: int          # bench clock number
    half: int           # 0: first half of the clock, 1: after the falling edge
    wires: int          # 16-bit levels on the wires (pads + devices + ui_in)
    out: int            # 16-bit pad values the chip shows in this half
    oe: int             # 16-bit PIN_OE (pins 8-14 are always driven)
    ui: int = 0         # ui_in as driven by the devices (input pins 8-15)
    extra: dict = field(default_factory=dict)


def pad(pin):
    return lambda s: (s.wires >> pin) & 1


def drive(pin):
    def get(s):
        if pin < 8 and not (s.oe >> pin) & 1:
            return None
        return (s.out >> pin) & 1
    return get


def out(pin):
    """The chip's output value for the pin, whether or not it is enabled."""
    return lambda s: (s.out >> pin) & 1


def oe(pin):
    return lambda s: (s.oe >> pin) & 1


def extra(name):
    return lambda s: s.extra.get(name)


class Probe:
    """Pin recorder. `bench.monitor(Probe(bench.core, bench))` records every clock
    of a ModelBench run; `probe.sample(core, ...)` records one clock by hand."""

    half_clock = True  # ModelBench then calls step2(early, wires)

    def __init__(self, core, bench=None):
        self.core = core
        self.bench = bench  # a ModelBench, to record ui_in
        self.samples = []  # two per clock: (first half, second half)
        self.clock = 0

    def step2(self, early, wires):
        c = self.core
        oe_ = c.pin_oe | 0x7F00
        ui = self.bench.ui_drive if self.bench else 0
        self.samples.append(Sample(self.clock, 0, early, c.pad_early(), oe_, ui))
        self.samples.append(Sample(self.clock, 1, wires, c.pin_out, oe_, ui))
        self.clock += 1

    def sample(self, core, dev_low=0, ui_drive=0, **extra):
        """Record the clock about to run (call before core.clock())."""
        early, _, _ = resolve(core.pad_early(), core.pin_oe, dev_low, ui_drive)
        wires, _, _ = resolve(core.pin_out, core.pin_oe, dev_low, ui_drive)
        oe_ = core.pin_oe | 0x7F00
        self.samples.append(Sample(self.clock, 0, early, core.pad_early(), oe_, ui_drive, dict(extra)))
        self.samples.append(Sample(self.clock, 1, wires, core.pin_out, oe_, ui_drive, dict(extra)))
        self.clock += 1

    def values(self, getter, start, end, half=False):
        """Values over clocks [start, end): one per clock (the second half,
        what the pin settles to), or two per clock with half=True."""
        sel = self.samples[2 * start:2 * end]
        return [getter(s) for s in (sel if half else sel[1::2])]

    def edges(self, getter, start=0, end=None, half=False):
        """Clocks (in half clocks with half=True) where the value changes."""
        v = self.values(getter, start, self.clock if end is None else end, half)
        base = start * (2 if half else 1)
        return [base + i for i in range(1, len(v)) if v[i] != v[i - 1]]


def runs(values, per_clock=1):
    """[(value, length in clocks)] of consecutive equal values."""
    out = []
    for v in values:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return [(v, n / per_clock if n % per_clock else n // per_clock) for v, n in out]


def _fmt_runs(rs):
    sym = {0: "0", 1: "1", None: "z"}
    return " ".join(f"{sym.get(v, v)}x{n:g}" for v, n in rs)


def _rows(values):
    upper, lower = [], []
    prev = values[0] if values else None
    for v in values:
        upper.append("_" if v == 1 else ("X" if v == "X" else " "))
        if v == "X":
            lower.append("X")
        elif v != prev and v is not None and prev is not None and prev != "X":
            lower.append("|")
        elif v is None:
            lower.append("-")
        else:
            lower.append("_" if v == 0 else " ")
        prev = v
    return "".join(upper).rstrip(), "".join(lower).rstrip()


def render(probe, signals, start, end, origin=None, scale=1, half=False,
           label_every=10, title=None, show_runs=True, notes=(), notes_name="bits"):
    """Draw `signals` over clocks [start, end). Clock numbers on the ruler
    are relative to `origin` (default: `start`). One column is `scale`
    clocks, or half a clock with half=True. A column whose clocks disagree
    is drawn `X`. `notes` is [(clock, text)]: labels written on their own
    row, starting at that clock (relative to `origin`). Below the drawing,
    each signal's run lengths in clocks (x.5 for half clocks): `0x16` is 16 clocks at 0, `z` is released."""
    origin = start if origin is None else origin
    per = 2 if half else 1
    cols = (end - start) * per // scale
    name_w = max(8, max(len(n) for n, _ in signals) + 2)
    labels, ticks = [" "] * (cols + 12), []
    for c in range(cols):
        clk = start + c * scale / per - origin
        on_label = clk == int(clk) and int(clk) % label_every == 0 and (c * scale) % per == 0
        ticks.append("|" if on_label else ("." if (c * scale) % per == 0 else " "))
        text = str(int(clk))
        if on_label and all(ch == " " for ch in labels[max(c - 1, 0):c + len(text) + 1]):
            labels[c:c + len(text)] = text  # skipped where it would touch the last label
    lines = []
    if title:
        lines += [f"# {t}" for t in title.splitlines()]
    width = scale / per
    unit = "1 column = " + ("half a clock" if width == 0.5 else f"{width:g} clock" + ("s" if width != 1 else ""))
    lines.append(f"{'clock':<{name_w}}{''.join(labels).rstrip()}    ({unit})")
    lines.append(f"{'':<{name_w}}{''.join(ticks).rstrip()}")
    if notes:
        row = [" "] * (cols + 16)
        for clk, text in notes:
            c = int((clk + origin - start) * per // scale)
            if 0 <= c < cols:
                row[c:c + len(text)] = text
        lines.append(f"{notes_name:<{name_w}}{''.join(row).rstrip()}")
    run_lines = []
    for name, get in signals:
        v = probe.values(get, start, end, half)
        cells = []
        for c in range(cols):
            chunk = v[c * scale:(c + 1) * scale]
            cells.append(chunk[0] if all(x == chunk[0] for x in chunk) else "X")
        up, lo = _rows(cells)
        lines.append(f"{'':<{name_w}}{up}".rstrip())
        lines.append(f"{name:<{name_w}}{lo}".rstrip())
        run_lines.append(f"{name:<{name_w}}{_fmt_runs(runs(v, per))}")
    if show_runs:
        lines.append("")
        lines.append(f"runs, in clocks, from clock {start - origin}:")
        lines += run_lines
    return "\n".join(lines) + "\n"


# ----- RTL waveforms -----

class VcdProbe(Probe):
    """A Probe filled from an RTL VCD: one sample per clock on the rising
    edge of `clk` (taken just before it, like the model's monitor), and one
    on the falling edge (the second half). Top-level tb signals by name:
    uio_out, uio_oe, uo_out, ui_in, rst_n, plus any 1-bit wire in `wires`
    (name -> pin) such as `uio0_pulled_up`."""

    def __init__(self, path, clk="clk", scope="tb", extra_wires=()):
        super().__init__(None)
        _, changes = _read_vcd(path, scope)
        want = {"uio_out", "uio_oe", "uo_out", "ui_in", clk, *extra_wires}
        state = {n: 0 for n in want}
        i = 0
        while i < len(changes):
            t = changes[i][0]
            before = dict(state)  # the values just before this time step
            while i < len(changes) and changes[i][0] == t:
                _, name, v = changes[i]
                if name in want:
                    state[name] = v
                i += 1
            if state[clk] != before[clk]:
                self._half(before, extra_wires, 1 if state[clk] else 0)

    def _half(self, st, extra_wires, half):
        uio = st["uio_out"] & st["uio_oe"]
        oe_ = st["uio_oe"] | 0x7F00
        out = st["uio_out"] | (st["uo_out"] & 0x7F) << 8
        wires = ((uio | ~st["uio_oe"]) & 0xFF) | (st["uo_out"] & 0x7F) << 8 | (st["ui_in"] & 0x80) << 8
        ex = {n: st[n] for n in extra_wires}
        if half == 1 and (not self.samples or self.samples[-1].half == 1):
            return  # a rising edge with no falling edge before it (start of dump)
        if half == 0 and self.samples and self.samples[-1].half == 0:
            return
        self.samples.append(Sample(self.clock, half, wires, out, oe_, st["ui_in"], ex))
        if half == 1:
            self.clock += 1


def _read_vcd(path, scope):
    """Minimal VCD reader: ({id: name}, [(time, name, int value)]) for the
    signals directly in `scope`. X and Z read as 0. An FST file is converted
    with fst2vcd (from GTKWave) when it is on the PATH."""
    if path.endswith(".fst") and not _is_vcd(path):
        if not shutil.which("fst2vcd"):
            raise RuntimeError("an FST file needs fst2vcd (GTKWave); or run the bench with FST= for VCD")
        text = subprocess.run(["fst2vcd", path], capture_output=True, text=True, check=True).stdout
    else:
        with open(path) as f:
            text = f.read()
    ids, changes, stack, t = {}, [], [], 0
    tokens = iter(text.split())
    for tok in tokens:
        if tok == "$scope":
            next(tokens)
            stack.append(next(tokens))
        elif tok == "$upscope":
            stack.pop()
        elif tok == "$var":
            _, _, ident, name = next(tokens), next(tokens), next(tokens), next(tokens)
            if stack and stack[-1] == scope:
                ids.setdefault(ident, name)
        elif tok.startswith("#"):
            t = int(tok[1:])
        elif tok[0] in "01xzXZ" and len(tok) > 1 and tok[1:] in ids:
            changes.append((t, ids[tok[1:]], int(tok[0]) if tok[0] in "01" else 0))
        elif tok[0] in "bB":
            ident = next(tokens)
            if ident in ids:
                bits = "".join(c if c in "01" else "0" for c in tok[1:])
                changes.append((t, ids[ident], int(bits or "0", 2)))
    return ids, changes


def _is_vcd(path):
    with open(path, "rb") as f:
        return f.read(1) == b"$"
