"""Round 7d (was 7c, 7b): the Round 6 attempts over a 1 ms host link, inputs checked grounded (stranger/ROUND7D-BOARD.md, ROUND7C-BOARD.md, ROUND7B-BOARD.md).

Round 7b is Round 7 (stranger/ROUND7-BOARD.md, pre-registered at a8853688,
superseded before any attempt ran) with one harness fix: the FTDI latency
timer is pinned at 1 ms for the life of the port (pin_latency), and the link
is measured before every try (link_check). Same attempts, programs, seeds,
plan, judges, predictions and rules. Its pre-registration is recorded in
stranger/round7d/PREREG; its output goes to stranger/round7d/board/ (Round 7d).

    python3 sw/board/round7.py check-link                 # board link only: identify, clock, read RTT
    python3 sw/board/round7.py preflight                  # no board: the pinned libirmp decodes
    python3 sw/board/round7.py run --group G [--xiao P]   # board: the pre-registered run
    python3 sw/board/round7.py manifest                   # rebuild manifest.json from the verdicts
    python3 sw/board/round7.py report [--judge judge.txt] [--run ID]

Round 7 is Round 6 (sw/board/round6.py, unchanged, imported) with ONE
declared change: the host reaches the Basys 3's UART-to-SPI bridge through
pyftdi over libusb (URL ftdi://0x0403:0x6010/2) with the FTDI latency timer
set to 1 ms, instead of the macOS FTDI serial driver (16 ms reads). The
attempts, seeds, capture plan (stranger/round7/plan.json = round6/plan.json),
bitstream, capture, conversion, judges and rules are Round 6's: every one of
them is the round6.py code path.

Harness fixes (ROUND7-BOARD.md, "Harness fixes"), none of which can change a
verdict:
  1. libirmp: round7_start.sh puts the pinned build first on the library
     path, and `preflight` proves it (decode of the dry-run capture in a
     child process, and the hash of every libirmp the child loaded).
  2. Every try has its own witness folder from the start: <name>.try<k>/.
     k is never reused; a folder or file is never overwritten.
  3. The manifest names the folder of the try that was judged. The verdict
     file <name>.board.json carries its manifest entry, so the two cannot
     disagree.
  4. A try that the runner process did not finish (crash, kill, Ctrl-C) is
     a harness fault, under the same limit of 3 tries: on restart its
     <name>.try<k>.started.json has no outcome, and the runner records
     <name>.try<k>.harness.json for it before the next try.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import round6 as r6                                       # noqa: E402  Round 6, unchanged

ROOT, STRANGER = r6.ROOT, r6.STRANGER
R7 = os.path.join(STRANGER, "round7")                     # plan.json, attempts.txt (Round 6's copies)
R7B = os.path.join(STRANGER, "round7d")                   # Round 7d (was 7c, 7b): PREREG and the board output
# The attempt list and plan are byte-identical copies of Round 6's (check_frozen).
r6.LIST = os.path.join(R7, "attempts.txt")
from pemu import sigrok_cli, witness                      # noqa: E402
from pemu.fpga import BAUD, LinkError, SerialLink         # noqa: E402
from pemu.model import A_PIN_IN, A_PIN_OUT                # noqa: E402

# Round 7d: JC1-JC4 (ui_in[1], ui_in[2], ui_in[3], ui_in[7] = Chronium pins 9,
# 10, 11, 15) must be wired to GND (ROUND7-BOARD.md "Inputs"). Left open, JC4's
# pull-up sets the reset strap ui_in[7] and reset drives pins 8-14 high
# (Round 7c's surprise FAILs). Checked after a reset, before each group.
INPUT_PINS = (9, 10, 11, 15)


def inputs_grounded(link, chip):
    """Reset, then read the input and output pins. Returns (ok, info): ok
    when every JC input reads 0 and pins 8-14 are driven low after reset."""
    link.reset()
    pin_in, pin_out = chip.read(A_PIN_IN), chip.read(A_PIN_OUT)
    high = [p for p in INPUT_PINS if pin_in >> p & 1]
    out_high = [p for p in range(8, 15) if pin_out >> p & 1]
    return not high and not out_high, {"pin_in": f"{pin_in:#06x}", "pin_out": f"{pin_out:#06x}",
                                        "inputs_high": high, "outputs_high_after_reset": out_high}

# ---------------------------------------------------------------- fixed in ROUND7-BOARD.md
FTDI_URL = "ftdi://0x0403:0x6010/2"      # Basys 3 FT2232HQ, channel B = the UART
LATENCY_TIMER_MS = 1
GATE_READ_MS = 2.0                       # stop before any attempt if the read round trip is above this
PYFTDI_VERSION, PYUSB_VERSION = "0.57.2", "1.3.1"
IRMP_SHA256 = "1217cb7a2893a29bf103d96933c5c69d2fa71386ee2bc0d3000ae48d261d30bd"
MAX_TRIES = r6.RETRIES + 1               # 3
# Exceptions that mean "the link to the board failed" (Round 6: a LinkError or
# serial error). Over pyftdi a serial error can also surface as these:
LINK_ERRORS = ("LinkError", "SerialException", "SerialTimeoutException", "FtdiError",
               "FtdiFeatureError", "UsbToolsError", "USBError", "USBTimeoutError",
               "NoBackendError")
FROZEN = ["sw/board/round7.py", "sw/board/round7_start.sh", "sw/board/round7_judge.sh",
          "sw/board/round6.py", ".github/workflows/round7-judge.yaml",
          "stranger/round7/plan.json", "stranger/round7/attempts.txt",
          "stranger/judge.py", "sw/pemu/sigrok.py", "sw/pemu/sigrok_cli.py",
          "sw/pemu/witness.py", "sw/pemu/fpga.py", "sw/board/pemu_board.py"]


def is_link_error(text):
    return bool(text) and any(n in text for n in LINK_ERRORS)


# ---------------------------------------------------------------- the one change: the link

def open_ftdi(url=FTDI_URL, latency_ms=LATENCY_TIMER_MS, serial_for_url=None):
    """The Basys 3's UART over pyftdi/libusb with the latency timer set.
    Returns (serial-like object, info for link.json)."""
    info = {"driver": "pyftdi/libusb", "url": url, "latency_timer_ms": latency_ms}
    if serial_for_url is None:
        import pyftdi
        import usb
        from pyftdi.serialext import serial_for_url
        info.update(pyftdi=pyftdi.__version__, pyusb=usb.__version__)
    ser = serial_for_url(url, baudrate=BAUD, timeout=1.0)
    pin_latency(ser, latency_ms)
    get = getattr(ser.udev, "get_latency_timer", None)
    if get:
        info["latency_timer_readback_ms"] = get()
    return ser, info


def pin_latency(ser, latency_ms):
    """Round 7b's fix (ROUND7B-BOARD.md, "Why Round 7b"). Keep the FTDI
    latency timer at latency_ms for the life of the port.

    pyftdi's serial object turns on its "dynamic latency" (timer 12 ms,
    doubling up to 200 ms after 50 empty reads, back to 12 on data) every
    time it reconfigures the port: on open, and on every change of
    ser.timeout (pyserial's setter calls _reconfigure_port). SerialLink.
    clock_hz() changes the timeout twice, so after Board() the pre-registered
    runner talks to the board at 12 ms, not 1 ms. Here the adaptation is
    switched off and the timer set again, now and after every reconfigure."""
    udev = ser.udev

    def pin():
        dyn = getattr(udev, "set_dynamic_latency", None)
        if dyn:
            dyn(0, 0, 0)                    # threshold 0: no adaptation
        udev.set_latency_timer(latency_ms)
    recon = getattr(ser, "_reconfigure_port", None)
    if recon is not None:
        def reconfigure(*a, **k):
            recon(*a, **k)
            pin()
        ser._reconfigure_port = reconfigure
    pin()


class Board(r6.Board):
    """Round 6's Board with the link opened by open_ftdi(). fake=True is
    Round 6's fake board (ModelSerial + simulated capture), unchanged."""

    def __init__(self, xiao, url=FTDI_URL, latency_ms=LATENCY_TIMER_MS, fake=False,
                 serial_for_url=None):
        if fake:
            r6.Board.__init__(self, None, None, fake=True)
            self.link_info = {"driver": "fake (ModelSerial)"}
            return
        self.fake = False
        ser, self.link_info = open_ftdi(url, latency_ms, serial_for_url)
        if serial_for_url is None:
            # pemu.fpga.SerialLink uses ser.sleep/ser.clock when present (the
            # model's time); a real port must not have them.
            assert not hasattr(ser, "sleep") and not hasattr(ser, "clock"), "unexpected port object"
        else:
            self.ser = ser                      # tests: a ModelSerial behind a pyftdi-shaped object
        self.link = SerialLink(ser=ser)
        self.chip = r6.pemu_board.Pemu(self.link)
        self.chip.check()
        hz = self.link.clock_hz()
        if hz is not None and abs(hz - r6.CLOCK) > r6.CLOCK * 1e-4:
            raise SystemExit(f"bridge reports {hz} Hz, not 50 MHz")
        # Round 7b: the timer as it is after clock_hz() (which reconfigures
        # the port), not only right after open; refuse to go on if it moved.
        get = getattr(ser.udev, "get_latency_timer", None)
        if get:
            self.link_info["latency_timer_after_setup_ms"] = after = get()
            if after != latency_ms:
                raise SystemExit(f"FTDI latency timer is {after} ms after setup, not {latency_ms} ms")
        self.xiao = xiao


# ---------------------------------------------------------------- tries, folders, never overwrite

def _xwrite(path, obj):
    """Create path with JSON content; never overwrite (O_EXCL), atomic."""
    part = path + ".part"
    with open(part, "x") as f:
        json.dump(obj, f, indent=1, default=str)
    if os.path.exists(path):
        os.remove(part)
        raise FileExistsError(f"{path} exists: never overwritten")
    os.rename(part, path)


def try_folder(out, name, k):
    return os.path.join(out, f"{name}.try{k}")


def tries_used(out, name):
    """Try numbers (>= 1) already used by any file or folder of this attempt:
    <name>.try<k>/, <name>.try<k>.*.json, .<name>.try<k>.raw.sr. Try 0 is
    Round 6's record of a failed wiring check, not a try."""
    ks = set()
    for fn in os.listdir(out):
        for pre in (name + ".try", "." + name + ".try"):
            if fn.startswith(pre):
                k = fn[len(pre):].split(".")[0]
                if k.isdigit() and int(k) > 0:
                    ks.add(int(k))
    return sorted(ks)


def faulted_tries(out, name):
    return [k for k in tries_used(out, name)
            if os.path.exists(os.path.join(out, f"{name}.try{k}.harness.json"))]


def recover(out, name, say=print):
    """Rule 4: a started try with no verdict and no harness record is a
    harness fault (the runner process ended during it)."""
    verdict = os.path.join(out, f"{name}.board.json")
    judged = json.load(open(verdict))["try"] if os.path.exists(verdict) else None
    for k in tries_used(out, name):
        if k == judged or os.path.exists(os.path.join(out, f"{name}.try{k}.harness.json")):
            continue
        started = os.path.join(out, f"{name}.try{k}.started.json")
        rec = json.load(open(started)) if os.path.exists(started) else {"name": name, "try": k}
        rec["harness_fault"] = ("runner: the runner process ended during this try (crash, kill or "
                                "stop) before a verdict; ROUND7-BOARD.md rule 'runner crash'")
        rec["left_behind"] = sorted(f for f in os.listdir(out) if f.startswith(f"{name}.try{k}")
                                    or f.startswith(f".{name}.try{k}"))
        _xwrite(os.path.join(out, f"{name}.try{k}.harness.json"), rec)
        say(f"{name}: try {k}: {rec['harness_fault']}")


# ---------------------------------------------------------------- one try (round6.board_one, folders fixed)

def judge_capture(name, att, vals, rate, pins_by_ch, want, crashed, folder, rec, source,
                  extra_logs=()):
    """round6.judge_capture with the folder named by the try (fix 2, 3): the
    witness records its real folder, and the manifest entry's file is inside
    it. Returns (meta, entry); writes no file outside the folder."""
    fb = os.path.basename(os.path.normpath(folder))
    w = witness.Witness(folder, f"Round 7: {name} on the board (try {rec['try']})" if "board" in source
                        else f"Round 7 fake board: {name} (try {rec['try']})",
                        f"stranger/{name}/attempt.py unchanged ({rec['ref']}), seed {rec['seed']}; "
                        f"{source}", ledger={
                            "attempt": f"stranger/{name}", "attempt_ref": rec["ref"],
                            "seed": rec["seed"], "decoder": att.DECODER, "try": rec["try"],
                            "capture": f"{rec.get('capture_kind')} {rate / 1e6:g} MHz, "
                                       f"{len(vals)} samples, XIAO GP0-GP3 = D2-D5",
                            "wiring": ", ".join(f"D{k + 2}<-pin {p}" for k, p in enumerate(pins_by_ch)
                                                if p is not None),
                            "host_link": rec.get("host_link", ""),
                            "source": source})
    w.w["folder"] = os.path.relpath(os.path.abspath(folder), ROOT).replace(os.sep, "/")
    raw_rel = f"captures/raw/{name}.sr"
    r6.write_raw_sr(w.path(raw_rel), vals, rate) if not rec.get("raw_path") else \
        w.add_file(rec["raw_path"], raw_rel)
    trace, first, nch = r6.judged_trace(vals, pins_by_ch, rate)
    dec_rate = rate * att.SAMPLERATE / r6.CLOCK
    meta = {"raw_samples": int(len(vals)), "raw_changes": nch, "first_sample_kept": first,
            "judged_samples": len(trace), "decoder_samplerate": dec_rate}
    if not trace:
        trace = [0] * 16
    res, got, bad = r6.decode(att, trace, dec_rate)
    if want is None:
        want = [f"<{name}: {crashed}>"]
    ok = got == want and not bad and crashed is None
    rel = f"captures/{name}.sr"
    sigrok_cli.write_sr(w.path(rel), trace, dec_rate)
    d = sigrok_cli.describe(att.DECODER, att.CHANNELS, dec_rate, getattr(att, "OPTIONS", {}),
                            getattr(att, "STACK", ()))
    rows = sigrok_cli.ann_rows(res)
    ids = [layer["id"] for layer in d["stack"]]
    lines = [f'{r[0]}-{r[1]} {r[2]}: {r[3]}: "{r[4]}"' for r in sigrok_cli._ordered(rows, ids)]
    w.capture(rel, d["P"], d["A"], [f"*={att.ANNOTATION}"], want, 0,
              note=f"judged trace: raw {raw_rel} cut and mapped by sw/board/round6.py "
                   f"(called by round7.py); decoder samplerate {dec_rate:g}; recorded decode "
                   f"from the stand-in", decode=lines)
    if crashed:
        w.note(f"scenario: {crashed} (a FAIL by judge.py's rule)")
    w.add_text("logs/record.json", json.dumps({k: v for k, v in rec.items() if k != "raw_path"},
                                              indent=1, default=str))
    for rel_log, text in extra_logs:
        w.add_text(rel_log, text)
    w.command(f"python3 sw/board/round7.py run --group {rec.get('group')} {name}")
    w.finish()
    meta.update(verdict="PASS" if ok else "FAIL", expected=len(want), decoded=len(got),
                in_order=r6.in_order(got, want), problems=bad[:5])
    if not ok:
        meta.update(want_head=want[:8], got_head=got[:8])
    entry = {"name": name, "file": f"{fb}/{rel}", "samples": len(trace),
             "samplerate_given": dec_rate, **d, "used": [f"*={att.ANNOTATION}"],
             "standin": rows, "check": name, "want": want, "annotation": att.ANNOTATION,
             "standin_verdict": meta["verdict"]}
    return meta, entry


def board_one(name, bd, plan, out, k, capture=None):
    """One try. round6.board_one, with: folder <name>.try<k>, a started
    marker, pyftdi link errors as link errors, the verdict file carrying its
    manifest entry. Returns the record; rec['harness_fault'] set on a fault."""
    pa = plan["attempts"][name]
    ref, same = r6.unchanged(name)
    if not same:
        raise SystemExit(f"stranger/{name} differs from {ref}: refusing (not the blind attempt)")
    att = r6.load(name)
    folder = try_folder(out, name, k)
    raw = os.path.join(out, f".{name}.try{k}.raw.sr")
    for p in (folder, raw):
        if os.path.exists(p):
            raise FileExistsError(f"{p} exists: a try is never reused")
    rec = {"name": name, "round": pa["round"], "ref": ref, "seed": r6.seed(name),
           "group": pa["group"], "capture_kind": pa["capture_kind"], "rate": pa["rate"],
           "samples": pa["samples"], "try": k, "folder": os.path.basename(folder),
           "decoder": att.DECODER, "host_link": bd.link_info.get("driver"),
           "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "loadavg_1m": round(os.getloadavg()[0], 2)}
    _xwrite(os.path.join(out, f"{name}.try{k}.started.json"), rec)
    link, chip = bd.link, bd.chip
    link.reset()
    cap = (capture or bd.capture)(pa["rate"], pa["samples"], raw, pa["pins_by_channel"])
    cap.start()
    t_sync = link.clock()
    link.sleep(r6.START_DELAY_S)
    b = r6.BoardBench(chip, link, pa["scenario_timeout_s"])
    t_a = link.clock()
    want, crashed = r6.play(att, b, r6.random.Random(r6.seed(name)))
    harness = crashed if is_link_error(crashed) else None
    try:
        link._drain()
    except Exception as e:                                 # noqa: BLE001
        if not is_link_error(type(e).__name__ + repr(e)):
            raise
        harness = harness or f"link: {e!r}"
    t_b = link.clock()
    window = pa["samples"] / pa["rate"]
    rec.update(scenario_s=round(t_b - t_a, 3), sync_to_scenario_start_s=round(t_a - t_sync, 4),
               sync_to_scenario_end_s=round(t_b - t_sync, 3), capture_window_s=window,
               host_writes=b.writes, host_reads=b.reads, crashed=crashed,
               devices_ignored=b.devices)
    try:
        cap.finish(window + 60)
    except LinkError as e:
        harness = harness or str(e)
    if harness is None and (t_b - t_sync) > window:
        harness = (f"harness: capture too short: the scenario ended {t_b - t_sync:.3f} s after "
                   f"the capture started, the window is {window:.3f} s")
    rec["harness_fault"] = harness
    rec["sigrok_cli_log"] = cap.log[-30:]
    if harness:
        _xwrite(os.path.join(out, f"{name}.try{k}.harness.json"), rec)
        return rec
    vals, rate = r6.read_raw_sr(raw)
    rec["raw_path"] = raw
    meta, entry = judge_capture(
        name, att, vals, rate, pa["pins_by_channel"], want, crashed, folder, rec,
        source=("fake board (--fake): ModelSerial, simulated capture" if bd.fake else
                "board: Basys 3 (lock bitstream) over pyftdi (latency timer 1 ms), captured by "
                "XIAO RP2040 (sigrok-pico)"),
        extra_logs=[("logs/sigrok-cli.txt", "\n".join(cap.log) + "\n")])
    rec.pop("raw_path", None)
    rec["judge"] = meta
    ch = r6.np.flatnonzero(r6.np.diff(vals.astype(r6.np.int16)))
    if len(ch) and ch[-1] > 0.99 * len(vals):
        rec["window_warning"] = "edges up to the end of the capture"
    rec["manifest_entry"] = entry
    _xwrite(os.path.join(out, f"{name}.board.json"), rec)      # the verdict: written once
    os.remove(raw)                                             # its copy is in the witness folder
    print(f"{name:20s} {meta['verdict']}  {meta['in_order']}/{meta['expected']} in order, "
          f"{len(meta['problems'])} warnings, {pa['rate'] / 1e6:g} MHz, try {k}", flush=True)
    return rec


def link_check(bd, n=20):
    """Round 7b: the link, measured before every try. OK when the FTDI
    latency timer reads back latency 1 ms and the median identify() round
    trip of n is within the gate. The fake board (ModelSerial) has no FTDI."""
    if getattr(bd, "link_info", {}).get("driver", "").startswith("fake"):
        return True, {"link": "fake"}
    info = {}
    get = getattr(getattr(getattr(bd.link, "ser", None), "udev", None), "get_latency_timer", None)
    if get:
        info["latency_timer_ms"] = get()
    ts = []
    for _ in range(n):
        t = bd.link.clock()
        bd.link.identify()
        ts.append((bd.link.clock() - t) * 1e3)
    ts.sort()
    info["identify_rtt_ms_median"] = round(ts[len(ts) // 2], 3)
    ok = info.get("latency_timer_ms", LATENCY_TIMER_MS) == LATENCY_TIMER_MS and \
        info["identify_rtt_ms_median"] <= GATE_READ_MS
    return ok, info


def attempt(name, bd, plan, out, say=print, capture=None):
    """Round 6's rule for one attempt: harness faults are retried up to 3
    tries in all (counting tries from earlier starts), a verdict is final."""
    if os.path.exists(os.path.join(out, f"{name}.board.json")):
        say(f"{name}: already judged, skipped")
        return "judged"
    recover(out, name, say)
    while True:
        faults = faulted_tries(out, name)
        if len(faults) >= MAX_TRIES:
            say(f"{name}: HARNESS FAULT after {len(faults)} tries (counted in M, not in N)")
            return "harness"
        used = tries_used(out, name)
        k = (max(used) + 1) if used else 1
        ok, info = link_check(bd)
        say(f"{name} try {k}: link check {'OK' if ok else 'FAILED'} {json.dumps(info)}")
        if not ok:
            raise SystemExit(f"LINK CHECK: {json.dumps(info)} is outside the gate "
                             f"(timer {LATENCY_TIMER_MS} ms, round trip <= {GATE_READ_MS} ms): "
                             f"stopped before {name} try {k} (not a try)")
        try:
            rec = board_one(name, bd, plan, out, k, capture=capture)
        except (SystemExit, KeyboardInterrupt):
            raise
        except Exception as e:                             # noqa: BLE001  rule 'runner crash'
            kind = "link" if is_link_error(type(e).__name__ + repr(e)) else "runner"
            rec = {"name": name, "try": k, "harness_fault": f"{kind}: {type(e).__name__}: {e}"}
            rec["traceback"] = r6.traceback.format_exc()[-4000:]
            hj = os.path.join(out, f"{name}.try{k}.harness.json")
            if not os.path.exists(hj):
                _xwrite(hj, rec)
            try:
                bd.link._sync()
            except Exception:                              # noqa: BLE001
                pass
        if not rec.get("harness_fault"):
            return "judged"
        say(f"{name}: try {k}: {rec['harness_fault']}")


# ---------------------------------------------------------------- manifest, frozen check, link

def write_manifest(out):
    """manifest.json from the verdict files: one entry per judged attempt,
    pointing into the folder of the try that was judged."""
    entries = []
    for fn in sorted(os.listdir(out)):
        if fn.endswith(".board.json"):
            r = json.load(open(os.path.join(out, fn)))
            e = r["manifest_entry"]
            if not e["file"].startswith(r["folder"] + "/") or not os.path.exists(
                    os.path.join(out, e["file"])):
                raise SystemExit(f"{fn}: manifest entry {e['file']} is not in {r['folder']}/")
            entries.append(e)
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump({"kind": "round7d", **sigrok_cli.standin_version(), "entries": entries}, f,
                  indent=1)
    return len(entries)


def check_frozen():
    p = os.path.join(R7B, "PREREG")
    if not os.path.exists(p):
        raise SystemExit("stranger/round7d/PREREG missing: the pre-registration is not recorded")
    commit = open(p).read().split()[0]
    r = subprocess.run(["git", "diff", "--quiet", commit, "--"] + FROZEN, cwd=ROOT)
    if r.returncode:
        raise SystemExit(f"{FROZEN} differ from the pre-registration commit {commit}: refusing")
    for a, b in (("round6/plan.json", "round7/plan.json"), ("round6/attempts.txt", "round7/attempts.txt")):
        if open(os.path.join(STRANGER, a), "rb").read() != open(os.path.join(STRANGER, b), "rb").read():
            raise SystemExit(f"stranger/{b} differs from stranger/{a}: refusing")
    return commit


def link_measure(bd, n_writes=2000, n_reads=200):
    """Round 6's link measurement, plus the round trip of each read."""
    thr = r6.link_throughput(bd, n_writes, n_reads)
    ts = []
    for _ in range(50):
        t = bd.link.clock()
        bd.link.identify()
        ts.append((bd.link.clock() - t) * 1e3)
    ts.sort()
    thr.update(identify_rtt_ms_median=round(ts[len(ts) // 2], 3), identify_rtt_ms_max=round(ts[-1], 3),
               **bd.link_info)
    return thr


def gate(thr):
    return thr["read_round_trip_ms"] <= GATE_READ_MS


# ---------------------------------------------------------------- commands

def cmd_run(a, bd=None, capture=None, ask=input):
    commit = "fake (no pre-registration check)" if a.fake else check_frozen()
    plan = json.load(open(os.path.join(R7, "plan.json")))
    out = a.out or os.path.join(R7B, "fake" if a.fake else "board")
    os.makedirs(out, exist_ok=True)
    if bd is None:
        bd = Board(None, fake=True) if a.fake else Board(a.xiao or r6.find_xiao(), a.link, a.latency_timer)
    log = open(os.path.join(out, "run.log"), "a")

    def say(s):
        print(s, flush=True)
        log.write(time.strftime("%Y-%m-%d %H:%M:%S ") + s + "\n")
        log.flush()
    say(f"round7d run, pre-registration {commit}, groups {a.group or 'all'}")
    thr = link_measure(bd, *((200, 20) if bd.fake else ()))
    say("link: " + json.dumps(thr))
    k = 1
    while os.path.exists(os.path.join(out, f"link-{k}.json")):
        k += 1
    _xwrite(os.path.join(out, f"link-{k}.json"), thr)
    if not gate(thr):
        say(f"GATE: read round trip {thr['read_round_trip_ms']} ms is above {GATE_READ_MS} ms: "
            "stopped before any attempt (not a run)")
        bd.link.close()
        return 2
    groups = [g for g in plan["groups"] if not a.group or g["group"] in a.group]
    for g in groups:
        names = [n for n in g["attempts"] if not a.names or n in a.names]
        if not names:
            continue
        say(f"group {g['group']}: load average {os.getloadavg()[0]:.2f}; wire " + ", ".join(
            f"XIAO {w['xiao_pin']} (GP{w['xiao_gpio']}, {w['sigrok']}) <- {w['basys3']} (pin {w['chronium_pin']})"
            for w in g["wires"]) + f"; attempts {names}")
        if not a.yes:
            ask("wired? press Enter ")
        ok = False
        for t in range(1, MAX_TRIES + 1):
            wd = os.path.join(out, f"wiring-group{g['group']}")
            os.makedirs(wd, exist_ok=True)
            n = 1
            while os.path.exists(os.path.join(wd, f"check{n}")):
                n += 1
            cd = os.path.join(wd, f"check{n}")
            os.makedirs(cd)
            ok, info = r6.wiring_check(bd, g, cd)
            say(f"group {g['group']} wiring check {n} {'PASS' if ok else 'FAIL'}: {info}")
            if ok:
                break
            if not a.yes:
                ask("fix the wiring, press Enter ")
        if ok:                                             # Round 7d: JC1-JC4 grounded
            for t in range(1, MAX_TRIES + 1):
                ok, info = inputs_grounded(bd.link, bd.chip)
                say(f"group {g['group']} inputs check {t} {'PASS' if ok else 'FAIL'}: {info}")
                if ok:
                    break
                if not a.yes:
                    ask("wire JC1, JC2, JC3 and JC4 to GND (JC5), press Enter ")
        if not ok:
            say(f"group {g['group']}: HARNESS FAULT (wiring), attempts not run: {names}")
            for n_ in names:
                p = os.path.join(out, f"{n_}.try0.harness.json")       # Round 6's name for it
                if not os.path.exists(p):
                    _xwrite(p, {"name": n_, "harness_fault": "wiring check failed 3 times"})
            continue
        for n_ in names:
            attempt(n_, bd, plan, out, say, capture=capture)
    n = write_manifest(out)
    say(f"manifest: {n} entries in {out}/manifest.json")
    bd.link.close()
    return 0


def cmd_check_link(a):
    bd = Board(None, a.link, a.latency_timer)
    thr = link_measure(bd, 200, 50)
    print(json.dumps(thr, indent=1))
    bd.link.close()
    ok = gate(thr)
    print(f"read round trip {thr['read_round_trip_ms']} ms: {'OK' if ok else 'ABOVE THE GATE'} "
          f"(gate {GATE_READ_MS} ms)")
    return 0 if ok else 1


PREFLIGHT_CHILD = r"""
import ctypes, hashlib, json, os, sys
sys.path.insert(0, {here!r})
import round6 as r6
name = "ir_irmp-r4"
d = os.path.join(r6.R6, "dry", name)
w = json.load(open(os.path.join(d, "witness.json")))
pa = json.load(open(os.path.join(r6.R6, "plan.json")))["attempts"][name]
att = r6.load(name)
vals, rate = r6.read_raw_sr(os.path.join(d, "captures", "raw", name + ".sr"))
trace, _, _ = r6.judged_trace(vals, pa["pins_by_channel"], rate)
res, got, bad = r6.decode(att, trace, rate * att.SAMPLERATE / r6.CLOCK)
libs = []
if sys.platform == "darwin":
    c = ctypes.CDLL(None)
    c._dyld_get_image_name.restype = ctypes.c_char_p
    for i in range(c._dyld_image_count()):
        p = c._dyld_get_image_name(i).decode()
        if "libirmp" in os.path.basename(p):
            libs.append([p, hashlib.sha256(open(p, "rb").read()).hexdigest()])
print(json.dumps({{"ok": got == w["captures"][0]["want"] and not bad, "decoded": len(got),
                  "libirmp": libs}}))
"""


def cmd_preflight(a):
    """No board. The decode step works in a fresh process with this
    environment, and every libirmp it loaded is the pinned build."""
    p = subprocess.run([sys.executable, "-c", PREFLIGHT_CHILD.format(here=HERE)], cwd=ROOT,
                       capture_output=True, text=True, timeout=600)
    if p.returncode:
        print(p.stdout[-2000:], p.stderr[-2000:])
        print(f"PREFLIGHT FAIL: the decode process ended with code {p.returncode}")
        return 1
    r = json.loads(p.stdout.strip().splitlines()[-1])
    libs_ok = bool(r["libirmp"]) and all(h == IRMP_SHA256 for _, h in r["libirmp"]) \
        if sys.platform == "darwin" else True
    print(json.dumps(r, indent=1))
    if not (r["ok"] and libs_ok):
        print("PREFLIGHT FAIL: " + ("libirmp is not the pinned build" if not libs_ok
                                    else "the dry-run capture did not decode as recorded"))
        return 1
    print("PREFLIGHT OK: ir_irmp-r4's dry-run capture decodes 8/8 with the pinned libirmp")
    return 0


def report(out, judge_txt=None, run_id=None):
    r6.R6 = R7                       # round6.report reads <R6>/plan.json: Round 7's copy
    txt = r6.report(out, judge_txt, run_id)
    head, rest = txt.split("\n", 1)
    head = head.replace("decode from the board's pins.",
                        "decode from the board's pins over a 1 ms host link. "
                        "Over the Mac's default 16 ms link, 19 of 37 did.")
    extra = []
    for fn in sorted(os.listdir(out)):
        if fn.endswith(".board.json"):
            r = json.load(open(os.path.join(out, fn)))
            extra.append(f"| `{r['name']}` | try {r['try']} | `{r['folder']}/` |")
    return head + "\n" + rest + "\n\nJudged try and witness folder:\n\n| attempt | try | folder |\n" \
        "|---|---|---|\n" + "\n".join(extra)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="round7.py")
    ap.add_argument("cmd", choices=("run", "check-link", "preflight", "manifest", "report"))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--link", default=FTDI_URL)
    ap.add_argument("--latency-timer", type=int, default=LATENCY_TIMER_MS)
    ap.add_argument("--xiao")
    ap.add_argument("--group", type=int, action="append")
    ap.add_argument("--yes", action="store_true", help="no prompts (wiring already right)")
    ap.add_argument("--fake", action="store_true",
                    help="run: the board path on ModelSerial with a simulated capture (no hardware)")
    ap.add_argument("--judge", help="report: sigrok_cli compare output")
    ap.add_argument("--run", help="report: the judge's run id")
    a = ap.parse_args(argv)
    if a.cmd != "run" and a.names:
        ap.error("attempt names only with run")
    if a.cmd == "run" and not a.fake and (a.link != FTDI_URL or a.latency_timer != LATENCY_TIMER_MS):
        ap.error("the pre-registered link is %s with latency timer %d ms" % (FTDI_URL, LATENCY_TIMER_MS))
    if a.cmd == "check-link":
        return cmd_check_link(a)
    if a.cmd == "preflight":
        return cmd_preflight(a)
    if a.cmd == "manifest":
        print(write_manifest(a.out or os.path.join(R7B, "board")), "entries")
        return 0
    if a.cmd == "report":
        print(report(a.out or os.path.join(R7B, "board"), a.judge, a.run))
        return 0
    return cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
