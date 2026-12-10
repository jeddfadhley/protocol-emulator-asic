"""`python3 -m pemu.lab witness STEP`: one lab step as a test/board/ witness folder.

The folder has the format of sw/pemu/witness.py (tools/check_witness.py
re-checks it): the scope CSVs and screenshots, the step's log (home paths
removed), results.txt (numbers the host printed), readings.txt (what the
operator typed from the scope screen), and limits that are re-measured from
those files. A FAIL is recorded like a PASS.

Limits from a scope CSV are measured by sw/pemu/scopecsv.py. Readings typed
from the scope screen are kept as INFO (they cannot be re-measured); the
operator's verdict is a bounded limit (1 = PASS), so a FAIL typed at the
bench makes the witness FAIL.
"""

import json
import os
import re
import time

from . import labsession as ls
from . import scopecsv, witness

NUM = r"([-+0-9.eE]+)"


def L(param, src, lo=None, hi=None, unit="", source="", **spec):
    return dict(param=param, src=src, lo=lo, hi=hi, unit=unit, source=source, spec=spec)


# src: a scope code ("A1": its CSV), "results" or "readings" (spec["key"])
LIMITS = {
    "grid": [
        L("edges off the 8.640 us grid (one acquisition)", "A1", 0, "2dt", "ns",
          "every edge a whole number of bit times (432 clocks at 50 MHz) after the trigger edge; "
          "bound = two sample intervals of this capture", stat="grid_resid_ns", ch=1,
          nominal_ns=8640),
        L("UART bit rate", "A1", 115741 * 0.999, 115741 * 1.001, "bit/s",
          "50 MHz / 432 = 115,741 Bd (lab.uart_divider); 0.1 % covers the scope timebase and "
          "the board oscillator", stat="bitrate", ch=1, nominal=115741),
        L("zoom: edge time near 86.40 us (one acquisition)", "A2", 86399, 86401, "ns",
          "10 bit times after the trigger edge; +-1 ns", stat="edge_times_ns", ch=1),
        L("contrast: tone periods on JA10", "A3", unit="ns", source="informational: the timing "
          "tool flags tone (the note period is data), so periods vary", stat="pulses_ns", ch=1,
          level=1),
        L("timing tool: uart_tx flagged (0 = no)", "results", 0, 0, "", "python3 -m pemu.timing "
          "programs/uart_tx.pasm", key="uart_uart_tx_flagged"),
        L("timing tool: tone flagged (1 = yes)", "results", 1, 1, "", "python3 -m pemu.timing "
          "programs/tone.pasm", key="contrast_tone_flagged"),
        L("zoom line width (typed from the persistence screen)", "readings", unit="ns",
          source="typed by the operator; the A2 screenshot is the record", key="a2_width_ns"),
    ],
    "amp": [
        L("BCLK frequency", "E1", 1.5625e6 * 0.999, 1.5625e6 * 1.001, "Hz",
          "50 MHz / 32 (plan-audio-shield.md); 0.1 % for the instruments", stat="freq", ch=1),
        L("LRCLK frequency", "E1", 48828 * 0.999, 48828 * 1.001, "Hz",
          "50 MHz / 1,024; MAX98357A LRCLK range 3: 30.4-50.4 kHz", stat="freq", ch=2),
        L("BCLK per frame", "E1", 32, 32, "", "MAX98357A: BCLK = 32, 48 or 64 x LRCLK",
          stat="per_frame", ch=1, ch2=2),
        L("DIN edges after a falling BCLK edge", "E1", 100, 100, "%", "I2S: data changes on "
          "the falling edge", stat="sync_falling", ch=1, ch2=3),
    ],
    "shield": [
        L("MCLK frequency", "F1", 12.5e6 * 0.999, 12.5e6 * 1.001, "Hz", "50 MHz / 4 "
          "(mclk.pasm, CLKDIV 1) = 256 x 48.828 kHz", stat="freq", ch=1),
        L("MCLK duty", "F1", 40, 60, "%", "SGTL5000 SYS_MCLK duty 40-60 % (datasheet "
          "timing table; re-check against the PDF, plan-audio-shield.md item 4)", stat="duty",
          ch=1),
        L("MCLK extra crossings of 1.65 V (ringing)", "F1", 0, 0, "", "plan: no ringing that "
          "crosses 0.8-2.0 V twice", stat="ring", ch=1),
        L("CHIP_ID PARTID", "results", 0xA0, 0xA0, "", "SGTL5000 datasheet: CHIP_ID[15:8] = "
          "0xA0", key="id_partid"),
        L("I2C SCL frequency", "G1", unit="Hz", source="informational: 100 kHz (CLKDIV 49)",
          stat="freq", ch=2),
        L("LINE OUT tone", "G2", 762.9 * 0.99, 762.9 * 1.01, "Hz", "48,828 Hz / 64 frames",
          stat="sine_freq", ch=1),
        L("LINE OUT mean", "G2", unit="V", source="informational: about 1.65 V bias",
          stat="mean_v", ch=1),
        L("LINE IN capture", "results", 995, 1005, "Hz", "generator 1 kHz; plan: the capture "
          "reports 1000 Hz", key="rx_rx_left_hz"),
    ],
    "reflex": [
        L(f"delay IN falling -> OUT rising, traffic {m} (one acquisition)", c, 60, 110, "ns",
          "chip 60-80 ns (3 clocks after the sampling edge, formal/lat_reflex.v) plus the "
          "board's fixed delay (about 12 ns, docs/board-probe.md) and probe skew; imem may add "
          "20 ns", stat="delay_ns", ch=1, ch2=2, max_ns=500)
        for m, c in (("none", "B1"), ("hammer", "B2"), ("imem", "B3"))
    ] + [
        L(f"typed {m} {k}", "readings", unit="ns" if k != "count" else "",
          source="typed by the operator from the scope's statistics; the screenshot is the record",
          key=f"{m}_{k}")
        for m in ("none", "hammer", "imem") for k in ("min", "max", "mean", "count")
    ],
    "i2c": [
        L("i2c_xiao GO (1 = GO)", "results", 1, 1, "", "plan-xiao-i2c.md GO list", key="go"),
        L("SCL periods during stretching", "H1", unit="ns", source="informational",
          stat="pulses_ns", ch=1, level=0),
    ],
    "eth": [
        L("eth_pico GO (1 = GO)", "results", 1, 1, "", "plan-eth-pico.md GO", key="ping_go"),
        L("Manchester pulse widths on JB7", "K1", 40, 110, "ns", "10 Mb/s Manchester: 50 or "
          "100 ns between transitions (pulses over 200 ns are idle, not counted)",
          stat="pulses_ns", ch=1, level=1, hi_ns=200),
    ],
    "clock": [
        L("clock period", "C1", 40 * 0.999, 40 * 1.001, "ns", "50 MHz / 2 (mclk.pasm, CLKDIV 0); "
          "the timing tool predicts 40.000 ns", stat="period_ns", ch=1),
        L("clock duty", "C1", unit="%", source="informational: 50 % predicted; edges belong to "
          "the FPGA driver and the probe", stat="duty", ch=1),
        L("typed period std dev", "readings", unit="ps", source="typed from the scope's "
          "statistics over 10,000 periods", key="period_std_ps"),
    ],
    "ws2812": [
        L(name, "D1", lo, hi, "ns", "WS2812B datasheet: 0.4/0.8/0.85/0.45 us +-150 ns",
          stat="ws2812", ch=1, **{"class": name})
        for name, lo, hi in (("T0H", 250, 550), ("T1H", 650, 950), ("T0L", 700, 1000),
                             ("T1L", 300, 600))
    ],
    "uart": [
        L("UART bit rate", "D2", 1562500 * 0.995, 1562500 * 1.005, "bit/s",
          "50 MHz / 32 exactly; 0.5 % covers the scope timebase and the oscillator",
          stat="bitrate", ch=1, nominal=1562500),
    ],
    "teensy-wipe": [
        L(f"pin {p} to {r}", "readings", unit="V", source="typed from the multimeter, 10 kohm "
          f"to the Teensy's {'3.3 V' if r == 'vcc' else 'GND'}", key=f"p{p}_{r}")
        for p in (23, 21, 20, 18, 19, 7, 8) for r in ("vcc", "gnd")
    ],
    "synth": [L("program loads printed", "results", unit="", source="informational",
                key="program_loads")],
    "check": [L("chip ID", "results", 0x5045, 0x5045, "", "pemu.fpga check", key="chip_id"),
              L("version", "results", 5, 5, "", "v5", key="version"),
              L("clock", "results", 49_995_000, 50_005_000, "Hz", "the bridge's C reply; 50 MHz "
                "+-0.01 %", key="clock_hz")],
}

PRIVATE_SUBS = [(re.compile(r"/Users/[^/\s]+"), "~"), (re.compile(r"/private/tmp/[^\s]*"), "<tmp>"),
                (re.compile(r"IdeaProjects/"), ""), (re.compile(r"claude-504"), "<tmp>")]


def clean(text):
    for rx, sub in PRIVATE_SUBS:
        text = rx.sub(sub, text)
    return text


def make_witness(args):
    root = ls.session_root(args.date, args.sim, args.session)
    key = args.step
    sdir = os.path.join(root, key)
    res = ls.load_result(root, key)
    if not res["parts"]:
        print(f"lab {key} has not run in {ls._rel(root)}")
        return 2
    sim = args.sim
    out = args.out or (os.path.join(root, "witness", f"{args.date}-scope-{key}") if sim else
                       os.path.join(ls.REPO, "test", "board", f"{args.date}-scope-{key}"))
    st = ls.STEPS[key]
    bitinfo = {}
    bj = os.path.join(root, "bitstream.json")
    if os.path.exists(bj):
        bitinfo = json.load(open(bj))
    check = ls.load_result(root, "check")["parts"].get("-", {}).get("results", {})
    scope_rd = ls.readings(root, "check")
    commits = sorted({c.get("commit") or "" for p in res["parts"].values() for c in p["commands"]} - {""})
    ledger = {
        "date": args.date,
        "board": {"name": "Digilent Basys 3 (Xilinx Artix-7 XC7A35T)" if not sim else
                  "none: the Python model (sw/pemu/model.py) behind a model of the FPGA bridge",
                  "chip_clock": f"{check.get('clock_hz', 0) / 1e6:.3f} MHz (the bridge's C reply)",
                  "chip_id": f"{check.get('chip_id', 0):#06x}, version {check.get('version', '?')}"},
        "bitstream": {"file": bitinfo.get("file"), "sha256": bitinfo.get("sha256"),
                      "built_by": (f"GitHub Actions run {bitinfo['run']} (the lock bitstream): "
                                   "SHA-256 equal to the downloaded artifact") if bitinfo.get("run")
                      else "not matched to a CI run on the bench"},
        "host_tool_commit": f"{ls.git_commit(ls.REPO)} (lab runner)"
                            + "".join(f"; {c} (step tool)" for c in commits),
        "probe": ("bench oscilloscope: " + ", ".join(f"{k} {v}" for k, v in scope_rd.items()
                                                     if k != "verdict")) if scope_rd else
                 ("none (simulation)" if sim else "bench oscilloscope (model not recorded)"),
    }
    host = {p: r["verdict"] for p, r in res["parts"].items()}
    rd = ls.readings(root, key)
    summary = (("SIMULATION REHEARSAL, not a measurement. " if sim else "") + st["caption"] +
               f" Host-side result per part: "
               + ", ".join(f"{p} {v}" for p, v in host.items()) + "."
               + (f" Operator's verdict from the scope: {rd['verdict']}." if "verdict" in rd else ""))
    notes = [f"Judge concern: {st['judge']}" if st["judge"] else "",
             "Scope jitter floor: " + (scope_rd.get("jitter_floor") or rd.get("jitter_floor") or
                                       "not recorded") + " (edge spreads include it).",
             "Typed readings are INFO: they come from the scope screen, which no script can "
             "re-read; the screenshots are the record."]
    if rd.get("note"):
        notes.append("Operator note: " + rd["note"])
    cmds = [clean(c["cmd"]) for p in res["parts"].values() for c in p["commands"]]
    w = witness.Witness(out, f"Lab bench: {st['title']}, {args.date}" + (" (SIM)" if sim else ""),
                        clean(summary), ledger, commands=cmds, notes=[n for n in notes if n])
    for name in ("log.txt", "results.txt", "readings.txt", "traffic.json", "result.json"):
        p = os.path.join(sdir, name)
        if os.path.exists(p):
            w.add_text(("logs/" if name == "log.txt" else "") + name, clean(open(p, errors="replace").read()))
    scope_dir = os.path.join(sdir, "scope")
    have = {}
    for f in sorted(os.listdir(scope_dir)) if os.path.isdir(scope_dir) else []:
        m = scopecsv.FILENAME.match(f)
        rel = w.add_file(os.path.join(scope_dir, f), "scope/" + f)
        if m and f.lower().endswith(".csv"):
            have[m.group(2).upper() + m.group(3)] = rel
    for sub in ("evidence", "eth-pico-bench", "captures"):
        d = os.path.join(sdir, sub)
        if os.path.isdir(d):
            for r, _, names in os.walk(d):
                for n in names:
                    src = os.path.join(r, n)
                    rel = os.path.join(sub, os.path.relpath(src, d))
                    if os.path.getsize(src) > 5_000_000:
                        continue
                    if n.endswith(witness.TEXT_EXT):
                        w.add_text(rel, clean(open(src, errors="replace").read()))
                    else:
                        w.add_file(src, rel)
    if "verdict" in rd:
        w.add_text("operator_verdict.txt", f"operator_verdict = {1 if rd['verdict'] == 'PASS' else 0}\n")
        w.limit("operator's verdict from the scope (1 = PASS)", 1, 1, "",
                "typed by the operator against the plan's pass criterion",
                {"kind": "log_regex", "file": "operator_verdict.txt",
                 "regex": r"^operator_verdict = " + NUM + "$"})
    missing = []
    for lim in LIMITS.get(key, []):
        spec, src = dict(lim["spec"]), lim["src"]
        hi = lim["hi"]
        if src in ("results", "readings"):
            f = "results.txt" if src == "results" else "readings.txt"
            vals = (ls.readings(root, key) if src == "readings" else
                    dict(ln.split(" = ", 1) for ln in open(os.path.join(sdir, f)).read().splitlines()
                         if " = " in ln) if os.path.exists(os.path.join(sdir, f)) else {})
            if spec["key"] not in vals:
                missing.append(f"{lim['param']} ({src}: {spec['key']} not recorded)")
                continue
            m = {"kind": "log_regex", "file": f,
                 "regex": r"^" + re.escape(spec["key"]) + r" = " + NUM + r"\b"}
        else:
            if src not in have:
                missing.append(f"{lim['param']} (scope CSV {src} not saved)")
                continue
            m = {"kind": "csv_scope", "file": have[src], **spec}
            if hi == "2dt":
                hi = round(2 * scopecsv.sample_interval(os.path.join(out, have[src])) * 1e9, 3)
        w.limit(lim["param"], lim["lo"], hi, lim["unit"], lim["source"], m)
    for msg in missing:
        w.note("Not measured: " + msg)
    verdict = w.finish()
    with open(os.path.join(sdir, "witness.txt"), "w") as f:
        f.write(f"{verdict} {ls._rel(out)} {time.strftime('%H:%M')}\n")
    print(f"witness {ls._rel(out)}: {verdict}  ({len(w.w['limits'])} limits, "
          f"{len(missing)} not measured)")
    print(open(os.path.join(out, "README.md")).read())
    if not sim:
        print("README row for test/board/README.md:\n"
              f"| [{os.path.basename(out)}]({os.path.basename(out)}/) | {st['title']} (bench "
              f"oscilloscope) | {verdict} |")
    return 0
