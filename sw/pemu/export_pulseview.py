"""Open a PEMU run in PulseView (sigrok's viewer), decoders already set up.

Writes, for one run, a VCD file, a sigrok session file (.sr) and a
PulseView session setup (.pvs) with the same base name. The .pvs names the
channels and stacks the sigrok decoders with their options (for example
uart on the TX pin at the program's baud rate, with dmx512 on top), so the
decoded rows appear as soon as the file is open:

    pulseview OUT/uart_tx.sr            # PulseView loads OUT/uart_tx.pvs with it
    pulseview -I vcd OUT/uart_tx.vcd    # the same, from the VCD

The decoders are sigrok's own; nothing here decodes anything.

Sources of a run:

    cd sw
    python -m pemu.export_pulseview list
    python -m pemu.export_pulseview check uart_tx OUT
        one of pemu.independent's checks on the cycle-exact model; the
        decoder setup is the one the check uses (channels, options, stack)
    python -m pemu.export_pulseview scenario spi OUT -P spi:clk=uio3:mosi=uio1:miso=uio2:cs=uio0
        any scenario (pemu.scenarios, or module.function under pemu) on the
        model, with decoders given in sigrok-cli's -P syntax
    python -m pemu.export_pulseview rtl ../test/tb.vcd OUT -P uart:tx=uo4:baudrate=1562500
        a waveform from the RTL tests (cd test; make FST=-vcd
        COCOTB_TEST_FILTER=test_uart_tx writes VCD into tb.fst), sampled at
        every rising edge of tb.clk
    python -m pemu.export_pulseview stamps OUT --program edge_stamp WORDS [WORDS ...]
        words the chip recorded with edge_stamp, edge_stamp_min,
        edge_stamp_any_min or record (one file per engine, 16-bit words in
        hex or decimal), converted to edges; see stamps_to_edges()

Channel names: bit k of a model trace is uio0-uio7 (k = 0-7), uo0-uo7
(8-15) or ui0-ui7 (16-23, ui_in as the devices drive it), as in
pemu.sigrok_cli. A wire a decoder reads is renamed after its role
(uart_tx, spi_clk, ...). -P accepts either kind of name, or a bit number.

Time: the VCD's $timescale is one sample (20 ns at 50 MHz). Checks that
run time-scaled (pemu.independent: 1-Wire, NEC, DALI, Wiegand, S.BUS in
their fast variants) are written at the "fake" sample rate the check
decodes them with, so the protocol's timing looks real in the viewer; the
VCD's $comment says so.
"""

import argparse
import asyncio
import importlib
import os
import re
import struct
import sys
import time

from . import sigrok
from .sigrok_cli import CHANNELS, write_sr

CLOCK = 50e6
TIME_RANGE = 1 << 16          # TIME is a 16-bit tick counter that wraps (docs/isa.md)


# ======================================================================
# Decoder stacks
# ======================================================================

def _coerce(pd_id, key, value):
    """An option value as the decoder's default type (int64, double or
    string): libsigrokdecode refuses a value of another type."""
    opts = {o["id"]: o for o in getattr(sigrok._load(pd_id), "options", ())}
    if key not in opts:
        raise KeyError(f"{pd_id} has no option {key!r}; it has {sorted(opts)}")
    default = opts[key]["default"]
    if isinstance(default, bool) or isinstance(default, str):
        return str(value)
    if isinstance(default, int):
        if float(value) != int(float(value)):
            raise ValueError(f"{pd_id} option {key}={value!r} must be an integer")
        return int(float(value))
    if isinstance(default, float):
        return float(value)
    return value


def _bit(name):
    """A channel given as uo4 / uio0 / ui2 or a bit number."""
    if isinstance(name, int) or str(name).isdigit():
        return int(name)
    if name in CHANNELS:
        return CHANNELS.index(name)
    raise KeyError(f"unknown pin {name!r}: use uio0-7, uo0-7, ui0-7 or a bit number")


def parse_stack(spec):
    """sigrok-cli's -P syntax, 'uart:tx=uo4:baudrate=115200,dmx512', into
    a stack: [{"id", "channels" {decoder channel: bit}, "options"}]."""
    layers = []
    for part in spec.split(","):
        bits = part.split(":")
        pd_id, chans, opts = bits[0], {}, {}
        cls = sigrok._load(pd_id)
        ids = [c["id"] for c in getattr(cls, "channels", ())] + \
              [c["id"] for c in getattr(cls, "optional_channels", ())]
        for kv in bits[1:]:
            k, v = kv.split("=", 1)
            if k in ids:
                chans[k] = _bit(v)
            else:
                opts[k] = _coerce(pd_id, k, v)
        layers.append({"id": pd_id, "channels": chans, "options": opts})
    return layers


def stack_from_call(call):
    """The stack of a recorded sigrok.decode() call (sigrok_cli.recording)."""
    layers = [{"id": call["pd"], "channels": dict(call["channels"]),
               "options": {k: _coerce(call["pd"], k, v) for k, v in call["options"].items()}}]
    layers += [{"id": u, "channels": {}, "options": {k: _coerce(u, k, v) for k, v in o.items()}}
               for u, o in call["stack"]]
    return layers


SHORT = {"onewire_link": "onewire", "usb_signalling": "usb", "rgb_led_ws281x": "ws2812"}


def channel_names(stacks, base=CHANNELS):
    """Pin names, with each wire a decoder reads named after its role
    (uart_tx, spi_clk, mdio)."""
    names = list(base)
    taken = set()
    for stack in stacks:
        pd = SHORT.get(stack[0]["id"], stack[0]["id"])
        for ch, bit in stack[0]["channels"].items():
            if bit not in taken:
                names[bit] = pd if ch == pd else f"{pd}_{ch}"
                taken.add(bit)
    return names


def cli_args(stack, names):
    """sigrok-cli -P / -A for a stack, with channels by name."""
    parts = []
    for layer in stack:
        kv = [f"{k}={names[b]}" for k, b in layer["channels"].items()]
        kv += [f"{k}={v!r}" if isinstance(v, float) else f"{k}={v}"
               for k, v in layer["options"].items()]
        parts.append(":".join([layer["id"]] + kv))
    return ",".join(parts), ",".join(layer["id"] for layer in stack)


# ======================================================================
# VCD
# ======================================================================

def _timescale(samplerate):
    """(text, sample period in fs, exact?) for one sample per VCD tick.
    sigrok's VCD input takes the sample rate as 1 / $timescale."""
    fs = round(1e15 / samplerate)
    for unit, scale in (("s", 10 ** 15), ("ms", 10 ** 12), ("us", 10 ** 9),
                        ("ns", 10 ** 6), ("ps", 10 ** 3), ("fs", 1)):
        if fs % scale == 0:
            return f"{fs // scale} {unit}", fs, abs(1e15 / fs - samplerate) < 1e-6 * samplerate
    raise AssertionError


_IDS = [chr(c) for c in range(33, 127) if chr(c) not in "#$"]   # no '#' or '$': kinder to readers


def _ident(k):
    s = ""
    while True:
        s += _IDS[k % len(_IDS)]
        k //= len(_IDS)
        if not k:
            return s


def write_vcd(path, initial, changes, end, samplerate, names, comment=""):
    """A VCD of 1-bit wires. `initial`: {name: level}; `changes`: sorted
    [(sample, name, level)]; `end`: the number of samples."""
    ts, fs, exact = _timescale(samplerate)
    order = list(names)
    ids = {n: _ident(k) for k, n in enumerate(order)}
    out = ["$version PEMU sw/pemu/export_pulseview.py $end",
           f"$comment sample rate {samplerate:g} Hz, one sample per tick"
           + ("" if exact else f" (rounded to {ts})")
           + (f"; {comment}" if comment else "") + " $end",
           f"$timescale {ts} $end", "$scope module pemu $end"]
    out += [f"$var wire 1 {ids[n]} {n} $end" for n in order]
    out += ["$upscope $end", "$enddefinitions $end", "#0"]
    out += [f"{initial[n]}{ids[n]}" for n in order]
    last = 0
    for t, n, v in changes:
        if n not in ids:
            continue
        if t != last:
            out.append(f"#{t}")
            last = t
        out.append(f"{v}{ids[n]}")
    if end > last:
        out.append(f"#{end}")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")


def samples_to_changes(samples, bits, names):
    """(initial, changes) of the chosen bits of a sample list."""
    mask = 0
    for b in bits:
        mask |= 1 << b
    prev = samples[0] & mask if samples else 0
    initial = {names[b]: (prev >> b) & 1 for b in bits}
    changes = []
    for i, v in enumerate(samples):
        v &= mask
        if v != prev:
            d = v ^ prev
            for b in bits:
                if d >> b & 1:
                    changes.append((i, names[b], (v >> b) & 1))
            prev = v
    return initial, changes


def read_vcd(path):
    """A small VCD reader: {full name: (width, [(time, value)])} and the
    timescale in fs. Vectors are integers (x and z read as 0). Full names
    are scope.path.name, e.g. tb.uo_out."""
    units = {"s": 10 ** 15, "ms": 10 ** 12, "us": 10 ** 9, "ns": 10 ** 6, "ps": 10 ** 3, "fs": 1}
    with open(path) as f:
        text = f.read()
    head, _, body = text.partition("$enddefinitions")
    m = re.search(r"\$timescale\s+(\d+)\s*(\w+)\s+\$end", head)
    ts = int(m.group(1)) * units[m.group(2)] if m else 10 ** 3
    sigs, by_id, scope = {}, {}, []
    toks = head.split()
    i = 0
    while i < len(toks):
        if toks[i] == "$scope":
            scope.append(toks[i + 2])
            i += 3
        elif toks[i] == "$upscope":
            scope.pop()
            i += 1
        elif toks[i] == "$var":
            width, ident, name = int(toks[i + 2]), toks[i + 3], toks[i + 4]
            full = ".".join(scope + [name])
            sigs.setdefault(full, (width, []))
            by_id.setdefault(ident, []).append(full)
            i += 5
        else:
            i += 1
    t = 0
    toks = body.split()[1:]           # after "$end"
    i = 0
    while i < len(toks):
        tok = toks[i]
        c = tok[0]
        if c == "#":
            t = int(tok[1:])
        elif c in "bB":
            val = int(re.sub("[xXzZ]", "0", tok[1:]), 2)
            for full in by_id.get(toks[i + 1], ()):
                sigs[full][1].append((t, val))
            i += 1
        elif c in "01xXzZ" and len(tok) > 1:
            for full in by_id.get(tok[1:], ()):
                sigs[full][1].append((t, 1 if c == "1" else 0))
        elif c in "rR":
            i += 1
        i += 1
    return sigs, ts


def vcd_samples(path):
    """Read back a VCD that write_vcd wrote: (samples, names, samplerate),
    one int per tick, bit k = names[k] (what sigrok's VCD input makes)."""
    sigs, ts = read_vcd(path)
    names = [n.split(".")[-1] for n in sigs]
    tracks = list(sigs.values())
    end = max((ch[-1][0] for _, ch in tracks if ch), default=0)
    with open(path) as f:
        body = f.read().partition("$enddefinitions")[2]
        stamps = [int(x[1:]) for x in body.split() if x.startswith("#")]
    end = max([end] + stamps)
    events = sorted((t, k, v) for k, (_, ch) in enumerate(tracks) for t, v in ch)
    samples, cur, i = [], 0, 0
    for s in range(end):
        while i < len(events) and events[i][0] <= s:
            t, k, v = events[i]
            cur = cur | (1 << k) if v else cur & ~(1 << k)
            i += 1
        samples.append(cur)
    return samples, names, 1e15 / ts


# ======================================================================
# PulseView session setup (.pvs)
# ======================================================================
# A .pvs is a QSettings INI file. Layout as PulseView 0.4.2 writes and reads
# it (pv/session.cpp save_settings, restore_settings, restore_setup and
# load_file, which also loads NAME.pvs next to a data file NAME.*;
# pv/data/decodesignal.cpp save_settings / restore_settings, which restore
# channel<id> by the decode channel's id; pv/globalsettings.cpp
# store_gvariant): decoder options are GVariants serialised as raw bytes
# (QByteArray), with their type string.

def gvariant(value):
    """(type string, bytes) as g_variant_get_data() gives them (little-
    endian machines): int64 'x', double 'd', string 's' (NUL-terminated)."""
    if isinstance(value, bool):
        raise TypeError("decoder options are int, float or str")
    if isinstance(value, int):
        return "x", struct.pack("<q", value)
    if isinstance(value, float):
        return "d", struct.pack("<d", value)
    return "s", str(value).encode() + b"\0"


def qt_bytearray(data):
    """A QByteArray as QSettings writes it in an INI file (Qt 5
    QSettingsPrivate::variantToString + iniEscapedString)."""
    out, esc_digit = [], False
    for b in data:
        ch = chr(b)
        if esc_digit and ch in "0123456789abcdefABCDEF":
            out.append("\\x%x" % b)
            continue
        esc_digit = False
        if b == 0:
            out.append("\\0")
            esc_digit = True
        elif ch in "\a\b\f\n\r\t\v":
            out.append("\\" + "abfnrtv"["\a\b\f\n\r\t\v".index(ch)])
        elif ch in '"\\':
            out.append("\\" + ch)
        elif b <= 0x1F or b >= 0x7F:
            out.append("\\x%x" % b)
            esc_digit = True
        else:
            out.append(ch)
    s = "@ByteArray(" + "".join(out) + ")"
    return f'"{s}"' if any(c in s for c in ";,=") else s


def qt_unescape(value):
    """Inverse of qt_bytearray for a value (tests; Qt's
    iniUnescapedStringList for the escapes we write)."""
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    assert value.startswith("@ByteArray(") and value.endswith(")"), value
    s, out, i = value[len("@ByteArray("):-1], bytearray(), 0
    simple = dict(zip("abfnrtv\"\\", b"\a\b\f\n\r\t\v\"\\"))
    while i < len(s):
        c = s[i]
        if c != "\\":
            out.append(ord(c))
            i += 1
            continue
        c = s[i + 1]
        i += 2
        if c == "x":
            j = i
            while j < len(s) and s[j] in "0123456789abcdefABCDEF":
                j += 1
            out.append(int(s[i:j], 16))
            i = j
        elif c in "01234567":
            j = i - 1
            while j < len(s) and s[j] in "01234567":
                j += 1
            out.append(int(s[i - 1:j], 8))
            i = j
        else:
            out.append(simple[c])
    return bytes(out)


def pvs_text(stacks, names, data_file=None, data_format=None, labels=None):
    """The .pvs text. `stacks`: decoder stacks (parse_stack layout, channel
    values are bit numbers into `names`). `data_file`: the .sr (format None)
    or a file for one of sigrok's input modules (data_format, e.g. 'vcd'),
    so that opening the .pvs opens the data too."""
    general = [f"decode_signals={len(stacks)}"]
    if data_file:
        general.insert(0, "device_type=" + ("inputfile" if data_format else "sessionfile"))
    out = ["[General]"] + general + [""]
    if data_file:
        out += ["[device]", f"filename={data_file}"]
        if data_format:
            out += [f"format={data_format}", "options=0"]
        out.append("")
    for k, stack in enumerate(stacks):
        lines = []
        # decode channel ids run over the stack: each decoder's channels,
        # then its optional ones (pv DecodeSignal::update_channel_list);
        # PulseView restores channel<id> by that id
        chan_id = 0
        for d, layer in enumerate(stack):
            cls = sigrok._load(layer["id"])
            lines += [f"decoder{d}\\id={layer['id']}", f"decoder{d}\\visible=true",
                      f"decoder{d}\\options={len(layer['options'])}"]
            for i, (key, val) in enumerate(layer["options"].items()):
                typ, data = gvariant(val)
                lines += [f"decoder{d}\\option{i}\\name={key}",
                          f"decoder{d}\\option{i}\\type={typ}",
                          f"decoder{d}\\option{i}\\value={qt_bytearray(data)}"]
            for c in list(getattr(cls, "channels", ())) + list(getattr(cls, "optional_channels", ())):
                bit = layer["channels"].get(c["id"])
                # initial_pin_state 2 = SRD_INITIAL_PIN_SAME_AS_SAMPLE0, PulseView's and
                # sigrok-cli's default (a missing key would restore as 0, "low")
                lines += [f"channel{chan_id}\\name={c['name']}",
                          f"channel{chan_id}\\initial_pin_state=2"]
                if bit is not None:
                    lines.append(f"channel{chan_id}\\assigned_signal_name={names[bit]}")
                chan_id += 1
        name = (labels or {}).get(k) or " > ".join(layer["id"] for layer in stack)
        out += [f"[decode_signal{k}]", f"name={name}", "enabled=true",
                f"decoders={len(stack)}", f"channels={chan_id}"] + lines + [""]
    return "\n".join(out)


def read_pvs(path):
    """{section: {key: value}} of a .pvs (an INI file; keys keep their \\)."""
    sec, cur = {}, None
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith(";"):
                continue
            if line.startswith("[") and line.endswith("]"):
                cur = sec.setdefault(line[1:-1], {})
            else:
                k, _, v = line.partition("=")
                cur[k] = v
    return sec


# ======================================================================
# Writing one run
# ======================================================================

def export_trace(outdir, name, samples, samplerate, stacks, all_pins=False, comment="",
                 base_names=CHANNELS):
    """Write OUT/name.vcd, .sr and .pvs for a model or RTL trace (ints,
    bit k = base_names[k]). Returns a dict with the paths and per stack
    the sigrok-cli -P / -A arguments."""
    os.makedirs(outdir, exist_ok=True)
    names = channel_names(stacks, base_names)
    used = sorted({b for s in stacks for b in s[0]["channels"].values()})
    if all_pins:
        bits = list(range(len(base_names)))
    else:
        seen = 0
        first = samples[0] if samples else 0
        for v in set(samples):
            seen |= v ^ first
        bits = sorted(set(used) | {b for b in range(len(base_names)) if seen >> b & 1})
    initial, changes = samples_to_changes(samples, bits, names)
    paths = {k: os.path.join(outdir, f"{name}.{k}") for k in ("vcd", "sr", "pvs")}
    write_vcd(paths["vcd"], initial, changes, len(samples), samplerate,
              [names[b] for b in bits], comment)
    write_sr(paths["sr"], samples, samplerate, names)
    with open(paths["pvs"], "w") as f:
        f.write(pvs_text(stacks, names, os.path.abspath(paths["sr"])))
    paths["cli"] = [cli_args(s, names) for s in stacks]
    paths["samples"] = len(samples)
    return paths


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def find_check(name, timing="all"):
    from . import independent
    for c in independent.checks(timing):
        if name in (_slug(c[0]), c[1], c[1].split(".")[-1]):
            return c
    raise KeyError(f"no check {name!r}; see `list`")


def export_check(name, outdir, all_pins=False):
    """Run a pemu.independent check on the model with its decoder calls
    recorded, and write each call's trace with that call's decoder stack.
    Returns [(file base, paths, call)]."""
    from . import independent
    from .sigrok_cli import recording
    proto, scen, pd, fn = find_check(name)
    with recording(independent) as calls:
        fn()                                # the check's own asserts must pass
    out = []
    for k, call in enumerate(calls):
        base = _slug(proto) + ("" if len(calls) == 1 else f"_{k + 1}")
        stack = stack_from_call(call)
        note = ""
        if abs(call["samplerate"] - CLOCK) > 1:
            note = (f"time-scaled check: the model ran {CLOCK / call['samplerate']:g}x faster "
                    "than real; this sample rate makes its timing look real")
        p = export_trace(outdir, base, call["trace"], call["samplerate"], [stack],
                         all_pins, note)
        out.append((base, p, call))
    return out


def find_scenario(name):
    from . import scenarios as sc
    for s in sc.SCENARIOS:
        if s.__name__ == name:
            return s
    mod, _, fn = name.rpartition(".")
    if mod:
        return getattr(importlib.import_module("." + mod, __package__), fn)
    raise KeyError(f"no scenario {name!r}")


def run_scenario(name, after=0):
    from .bench import ModelBench
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    asyncio.run(find_scenario(name)(b))
    if after:
        asyncio.run(b.run(after))
    return tr.samples


# ----- RTL waveforms -----

def rtl_trace(path, top="tb"):
    """A model-style trace (bit k = CHANNELS[k]) from a VCD of the RTL
    testbench (test/tb.v): sampled after every rising edge of top.clk.
    The uio wires are uio_out where uio_oe drives them, else uio_in."""
    sigs, ts = read_vcd(path)

    def get(n):
        if f"{top}.{n}" not in sigs:
            raise KeyError(f"{path} has no {top}.{n}")
        return sigs[f"{top}.{n}"][1]
    clk = get("clk")
    rises = [t for (t, v), (_, p) in zip(clk[1:], clk) if v == 1 and p == 0]
    tracks = [get(n) for n in ("uo_out", "uio_out", "uio_oe", "uio_in", "ui_in")]
    idx, cur, samples, same = [0] * 5, [0] * 5, [], {}
    for t in rises:
        for k, tr in enumerate(tracks):
            i = idx[k]
            while i < len(tr) and tr[i][0] <= t:
                cur[k] = tr[i][1]
                i += 1
            idx[k] = i
        uo, uout, oe, uin, ui = cur
        uio = (uout & oe) | (uin & ~oe & 0xFF)
        v = uio | uo << 8 | ui << 16
        samples.append(same.setdefault(v, v))
    if len(rises) < 2:
        raise ValueError(f"{path}: {top}.clk has fewer than two rising edges")
    diffs = [b - a for a, b in zip(rises, rises[1:])]
    period = max(set(diffs), key=diffs.count) * ts           # the usual clock period, in fs
    return samples, 1e15 / period


# ----- edge_stamp / record words -----

def read_words(path):
    """16-bit words from a text file: hex (0x.. or bare hex) or decimal,
    separated by whitespace or commas; # starts a comment."""
    out = []
    with open(path) as f:
        for line in f:
            for tok in re.split(r"[\s,]+", line.split("#")[0].strip()):
                if tok:
                    out.append(int(tok, 0) if tok.lower().startswith("0x") or tok.isdigit()
                               else int(tok, 16))
    return [w & 0xFFFF for w in out]


def stamps_to_edges(words, program="edge_stamp", level0=None, min_gap=None):
    """Edge times (in ticks, from the engine's start) and levels from words
    an engine recorded. Returns (start level, [(tick, level after)],
    notes), notes listing every place the 16-bit TIME may have hidden time.

    edge_stamp, edge_stamp_min: TIME of every edge, rising first.
    edge_stamp_any_min: TIME of every edge from the start; the first may be
        falling, so the starting level (PIN_IN read before the start) must
        be given as level0.
    record: word 0 bit 0 = the level after the first edge, word 1 = ticks
        from the start to it, then ticks between edges (record.pasm).

    The 16-bit wrap: TIME counts ticks modulo 65,536 (1.31 ms at CLKDIV 0),
    so the words give every gap only modulo 65,536. This assumes no gap
    reached 65,536 ticks (and that the first edge came within 65,536 ticks
    of the start). Nothing in the words can show that a gap was longer:
    a signal with longer gaps needs a larger CLKDIV (a coarser tick). A
    difference of 0 cannot be a real gap (edges are at least 3 ticks
    apart), so it is taken as exactly 65,536 and noted; a difference
    below `min_gap` is noted as a wrap or a missed edge."""
    notes = []
    if program == "record":
        if len(words) < 1:
            return (level0 or 0), [], notes
        after0 = words[0] & 1
        start = 1 - after0
        gaps = words[1:]
        min_gap = 6 if min_gap is None else min_gap
    elif program in ("edge_stamp", "edge_stamp_min", "edge_stamp_any_min"):
        if program == "edge_stamp_any_min":
            if level0 is None:
                raise ValueError("edge_stamp_any_min stamps a falling edge first if the "
                                 "line starts high: give the starting level (--level0)")
            start = level0
        else:
            start = 0
        gaps = [words[0]] if words else []
        gaps += [(b - a) % TIME_RANGE for a, b in zip(words, words[1:])]
        min_gap = 3 if min_gap is None else min_gap
    else:
        raise ValueError(f"unknown program {program!r}")
    t, level, edges = 0, start, []
    for k, g in enumerate(gaps):
        if g == 0:
            g = TIME_RANGE
            notes.append((k, "difference 0: taken as exactly 65,536 ticks (a wrap); "
                             "it could be any multiple"))
        elif k and g < min_gap:
            notes.append((k, f"gap of {g} ticks is below the program's {min_gap}: "
                             "a wrap (65,536 more) or a missed edge"))
        t += g
        level ^= 1
        edges.append((t, level))
    return start, edges, notes


def export_stamps(outdir, name, channels, program, clkdiv=0, clock=CLOCK, level0=None,
                  stacks=(), names=None):
    """Write OUT/name.vcd + .pvs from per-engine word lists (`channels`:
    one list per engine, all started on the same clock with the same
    CLKDIV, so they share one time base). Returns (paths, notes)."""
    os.makedirs(outdir, exist_ok=True)
    names = list(names or [f"ch{k}" for k in range(len(channels))])
    if len(channels) > 3:
        raise ValueError("v5 has three engines: at most three channels")
    initial, changes, notes, end = {}, [], [], 0
    for k, words in enumerate(channels):
        lv = level0[k] if isinstance(level0, (list, tuple)) else level0
        start, edges, n = stamps_to_edges(words, program, lv)
        initial[names[k]] = start
        changes += [(t, names[k], v) for t, v in edges]
        notes += [(names[k], i, msg) for i, msg in n]
        end = max(end, edges[-1][0] + 1 if edges else 0)
    changes.sort()
    rate = clock / (clkdiv + 1)               # one VCD tick = one engine tick
    longest = max((b[0] - a[0] for a, b in zip(changes, changes[1:])), default=0)
    comment = (f"{program} words, CLKDIV {clkdiv}: one tick = {(clkdiv + 1) / clock * 1e9:g} ns. "
               "TIME is 16-bit: assumes every gap between edges was under 65536 ticks "
               f"({TIME_RANGE * (clkdiv + 1) / clock * 1e3:.3g} ms); the words cannot show a "
               "longer one" + (f"; {len(notes)} place(s) noted" if notes else ""))
    paths = {k: os.path.join(outdir, f"{name}.{k}") for k in ("vcd", "pvs")}
    write_vcd(paths["vcd"], initial, changes, end + 10, rate, names, comment)
    stacks = list(stacks)
    with open(paths["pvs"], "w") as f:
        f.write(pvs_text(stacks, names, os.path.abspath(paths["vcd"]), "vcd"))
    paths["cli"] = [cli_args(s, names) for s in stacks]
    paths["longest_gap"] = longest
    return paths, notes


# ======================================================================
# CLI
# ======================================================================

def _report(name, p):
    print(f"wrote {p['vcd']}" + (f", {p['sr']}" if "sr" in p else "") + f", {p['pvs']}")
    for P, A in p.get("cli", ()):
        print(f"  decoders: {P}")
    if "sr" in p:
        print(f"  open:     pulseview {p['sr']}")
    print(f"  or:       pulseview -I vcd {p['vcd']}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pemu.export_pulseview",
                                 description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="the checks and scenarios that can be exported")
    c = sub.add_parser("check", help="a pemu.independent check, with its decoders")
    c.add_argument("name")
    c.add_argument("outdir")
    c.add_argument("--all-pins", action="store_true", help="every pin, not only the active ones")
    s = sub.add_parser("scenario", help="any scenario on the model")
    s.add_argument("name")
    s.add_argument("outdir")
    s.add_argument("-P", "--decoder", action="append", default=[],
                   help="decoder stack in sigrok-cli -P syntax (repeatable)")
    s.add_argument("--after", type=int, default=0, help="clocks to keep running afterwards")
    s.add_argument("--all-pins", action="store_true")
    r = sub.add_parser("rtl", help="a VCD of the RTL testbench (test/tb.v)")
    r.add_argument("vcd")
    r.add_argument("outdir")
    r.add_argument("-P", "--decoder", action="append", default=[])
    r.add_argument("--name", default=None)
    r.add_argument("--top", default="tb")
    r.add_argument("--all-pins", action="store_true")
    t = sub.add_parser("stamps", help="edge_stamp / record words from the chip")
    t.add_argument("outdir")
    t.add_argument("words", nargs="+", help="one word file per engine (at most 3)")
    t.add_argument("--program", default="edge_stamp",
                   choices=["edge_stamp", "edge_stamp_min", "edge_stamp_any_min", "record"])
    t.add_argument("--clkdiv", type=int, default=0)
    t.add_argument("--clock", type=float, default=CLOCK, help="chip clock in Hz")
    t.add_argument("--level0", type=int, default=None,
                   help="starting level (edge_stamp_any_min only)")
    t.add_argument("--names", default=None, help="channel names, comma separated")
    t.add_argument("--name", default="stamps")
    t.add_argument("-P", "--decoder", action="append", default=[],
                   help="decoder stack; channels by the names given in --names")
    a = ap.parse_args(argv)

    if a.cmd == "list":
        from . import independent
        from . import scenarios as sc
        print("checks (decoders preset):")
        for proto, scen, pd, _ in independent.checks("all"):
            print(f"  {_slug(proto):22} {pd}")
        print("scenarios (give decoders with -P):")
        print("  " + " ".join(x.__name__ for x in sc.SCENARIOS))
        return 0
    if a.cmd == "check":
        t0 = time.time()
        for base, p, call in export_check(a.name, a.outdir, a.all_pins):
            _report(base, p)
        print(f"({time.time() - t0:.1f} s)")
        return 0
    if a.cmd == "scenario":
        samples = run_scenario(a.name, a.after)
        stacks = [parse_stack(d) for d in a.decoder]
        _report(a.name, export_trace(a.outdir, a.name.split(".")[-1], samples, CLOCK,
                                     stacks, a.all_pins))
        return 0
    if a.cmd == "rtl":
        samples, rate = rtl_trace(a.vcd, a.top)
        stacks = [parse_stack(d) for d in a.decoder]
        name = a.name or os.path.splitext(os.path.basename(a.vcd))[0] + "_rtl"
        _report(name, export_trace(a.outdir, name, samples, rate, stacks, a.all_pins,
                                   f"RTL testbench {a.top}, sampled at rising clk"))
        return 0
    if a.cmd == "stamps":
        chans = [read_words(w) for w in a.words]
        names = a.names.split(",") if a.names else [f"ch{k}" for k in range(len(chans))]
        base = names + CHANNELS
        stacks = []
        for d in a.decoder:            # channels by our names: map them to indices
            stacks.append(parse_stack(re.sub(
                r"=(\w+)", lambda m: "=" + (str(base.index(m.group(1))) if m.group(1) in names
                                             else m.group(1)), d)))
        p, notes = export_stamps(a.outdir, a.name, chans, a.program, a.clkdiv, a.clock,
                                 a.level0, stacks, names)
        _report(a.name, p)
        print(f"  longest gap {p['longest_gap']} ticks. TIME is 16-bit: a gap of 65,536 ticks "
              "or more would show up 65,536 ticks short, and the words cannot tell")
        for n, i, msg in notes:
            print(f"  note: {n} edge {i}: {msg}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
