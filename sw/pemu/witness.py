"""Board-run witnesses: one folder per run that a stranger can re-check.

A witness folder (test/board/<date>-<what>/) holds everything one board run
produced and everything needed to judge it again without us:

    witness.json   the record: what ran, on which board and probe, the host
                   tool's commit, the bitstream's SHA-256, every capture with
                   its decoder setup and verdict, and every limit (datasheet,
                   protocol or stated claim) next to the value measured
    run.txt        the exact commands, in order          (rendered from witness.json)
    ledger.txt     commit, bitstream, board, probe, rates (rendered from witness.json)
    README.md      a table of the limits and verdicts     (rendered from witness.json)
    captures/      raw captures (sigrok session files .sr; raw dumps)
    decode/        sigrok-cli's annotations for each capture, one per line
    logs/          the terminal output of each command, unedited
    SHA256SUMS     SHA-256 of every other file (sha256sum -c format)

`check(folder)` re-hashes every file, re-renders the three text files and
compares, re-measures every limit from the raw files and recomputes its
verdict, re-decodes every capture with the real sigrok-cli and compares the
annotations and the verdict, and recomputes the run's verdict. Any
difference is a failure. `controls(folder)` breaks copies of the folder on
purpose (an edited file, a flipped verdict, a changed number, a forged
capture with its decode and hashes redone); each copy must fail the check.

    python3 tools/check_witness.py                 # every test/board/*/
    python3 tools/check_witness.py --control DIR   # and the broken copies

Measurements (the "measure" of a limit), all recomputed from files:
    sr_pulses   widths of the high (level 1) or low (level 0) pulses of one
                channel of a .sr capture, those in [lo_ns, hi_ns]; optional
                "after": only pulses that follow a pulse of the other level
                in that range (e.g. the mark after a DMX break)
    sr_bitrate  bit rate of one channel: every inner pulse is rounded to a
                whole number of bits at the nominal rate (at most max_units),
                rate = total bits / total time
    sr_tones    square-wave notes on one channel: each run of equal periods
                (within 3 %) of at least 20 cycles is a note; its error in
                cents from the nearest A440 equal-tempered note
    json_hist   a histogram [[bin, count], ...] in a JSON file: the lowest
                and highest bin with a count (times bin_ns), or their span
    json_values numbers at a path in a JSON file (a list or dict is walked;
                "key" picks a field of each item)
    log_regex   every match of a regex in a text file (group 1, commas
                dropped); stat "count" gives the number of matches
    wav_seconds length of a WAV file
    boardall_diff  board-all (sw/pemu/boardall.py): the number of ways a
                board record differs from the model's reference, recomputed
                from the two files (changes, clocks, CRC-32s, counts)

A limit passes when every measured value lies in [lo, hi] (either may be
open) and at least one value was measured. A limit with neither bound is
INFO. The run's verdict is PASS when every capture and every bounded limit
passes, else FAIL.
"""

import copy
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import wave

SCHEMA = "chronium-witness/1"
SUMS = "SHA256SUMS"
RENDERED = ("run.txt", "ledger.txt", "README.md")
TEXT_EXT = (".txt", ".json", ".md", ".log", ".py", ".csv", ".tsv")
# Nothing private may be published: home directories and scratch paths.
PRIVATE = [re.compile(p) for p in (r"/Users/", r"IdeaProjects", r"claude-504", r"/home/(?!runner)")]


# ----------------------------------------------------------------- hashing

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def files(folder):
    """Every file under folder, relative, sorted, except SHA256SUMS."""
    out = []
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/")
            if rel != SUMS and not n.startswith("."):
                out.append(rel)
    return sorted(out)


def write_sums(folder):
    lines = [f"{sha256_file(os.path.join(folder, r))}  {r}" for r in files(folder)]
    with open(os.path.join(folder, SUMS), "w") as f:
        f.write("\n".join(lines) + "\n")


def verify_sums(folder):
    p = os.path.join(folder, SUMS)
    if not os.path.exists(p):
        return [f"{SUMS} missing"]
    problems, listed = [], set()
    for ln in open(p).read().splitlines():
        m = re.match(r"^([0-9a-f]{64})  (.+)$", ln)
        if not m:
            problems.append(f"{SUMS}: bad line {ln!r}")
            continue
        rel = m.group(2)
        listed.add(rel)
        q = os.path.join(folder, rel)
        if not os.path.isfile(q):
            problems.append(f"{rel}: listed in {SUMS} but missing")
        elif sha256_file(q) != m.group(1):
            problems.append(f"{rel}: SHA-256 differs from {SUMS}")
    for rel in files(folder):
        if rel not in listed:
            problems.append(f"{rel}: not listed in {SUMS}")
    return problems


# ----------------------------------------------------------------- captures

def _channel_bits(path, channel):
    from .sigrok_cli import CHANNELS, read_sr
    samples, rate = read_sr(path)
    k = CHANNELS.index(channel)
    return [(s >> k) & 1 for s in samples], rate


def _runs(bits):
    """(level, start, length) of every run of equal samples."""
    out, start = [], 0
    for i in range(1, len(bits) + 1):
        if i == len(bits) or bits[i] != bits[start]:
            out.append((bits[start], start, i - start))
            start = i
    return out


def _rnd(x):
    """Whole numbers exact, others to 10 significant digits (stable in JSON)."""
    x = float(x)
    return x if x.is_integer() else float(f"{x:.10g}")


def _span(vals):
    return {"n": len(vals), "min": _rnd(min(vals)) if vals else None,
            "max": _rnd(max(vals)) if vals else None}


def _sr_pulses(folder, m):
    bits, rate = _channel_bits(os.path.join(folder, m["file"]), m["channel"])
    runs = _runs(bits)[1:-1]                  # the first and last runs are cut by the capture
    ns = 1e9 / rate
    lo, hi = m.get("lo_ns", 0), m.get("hi_ns", float("inf"))
    after = m.get("after")
    vals = []
    for k, (lv, _, n) in enumerate(runs):
        w = n * ns
        if lv != m["level"] or not lo <= w <= hi:
            continue
        if after:
            if k == 0 or not after[0] <= runs[k - 1][2] * ns <= after[1]:
                continue
        vals.append(w)
    return _span(vals)


def _sr_bitrate(folder, m):
    bits, rate = _channel_bits(os.path.join(folder, m["file"]), m["channel"])
    t = rate / m["nominal"]                     # samples per bit at the nominal rate
    total_s = total_bits = count = 0
    for _, _, n in _runs(bits)[1:-1]:
        k = round(n / t)
        if 1 <= k <= m.get("max_units", 10):
            total_s += n
            total_bits += k
            count += 1
    if not total_bits:
        return {"n": 0, "min": None, "max": None}
    r = _rnd(rate * total_bits / total_s)
    return {"n": count, "min": r, "max": r}


def tones(bits, rate, min_cycles=20, tol=0.03):
    """Notes of a square wave: [(Hz, cents from equal temperament, cycles)]."""
    rises = [i for i in range(1, len(bits)) if bits[i] and not bits[i - 1]]
    segs, seg = [], rises[:1]
    for a, b in zip(rises, rises[1:]):
        cur = (seg[-1] - seg[0]) / (len(seg) - 1) if len(seg) > 1 else None
        if cur is None or abs((b - a) - cur) <= tol * cur:
            seg.append(b)
        else:
            if len(seg) > min_cycles:
                segs.append(seg)
            seg = [a, b]
    if len(seg) > min_cycles:
        segs.append(seg)
    out = []
    for s in segs:
        f = (len(s) - 1) * rate / (s[-1] - s[0])
        x = 1200 * math.log2(f / 440)
        out.append((f, x - 100 * round(x / 100), len(s) - 1))
    return out


def _sr_tones(folder, m):
    bits, rate = _channel_bits(os.path.join(folder, m["file"]), m["channel"])
    return _span([c for _, c, _ in tones(bits, rate)])


def _walk(obj, path):
    """Follow path into obj; None if any step is missing (nothing measured)."""
    for p in path:
        try:
            obj = obj[p]
        except (KeyError, IndexError, TypeError):
            return None
    return obj


def _json_values(folder, m):
    with open(os.path.join(folder, m["file"])) as f:
        obj = _walk(json.load(f), m.get("path", []))
    items = (list(obj.values()) if isinstance(obj, dict) else obj if isinstance(obj, list)
             else [] if obj is None else [obj])
    if "key" in m:
        items = [x[m["key"]] for x in items if isinstance(x, dict) and m["key"] in x]
    vals = [float(x) for x in items if isinstance(x, (int, float)) and not isinstance(x, bool)]
    vals += [float(int(x)) for x in items if isinstance(x, bool)]
    return _span(vals)


def _json_hist(folder, m):
    with open(os.path.join(folder, m["file"])) as f:
        hist = _walk(json.load(f), m["path"]) or []
    bins = [b for b, c in hist if c > 0]
    n = sum(c for _, c in hist)
    if not bins:
        return {"n": 0, "min": None, "max": None}
    lo, hi = min(bins) * m["bin_ns"], max(bins) * m["bin_ns"]
    if m.get("stat") == "span":
        return {"n": n, "min": _rnd(hi - lo), "max": _rnd(hi - lo)}
    return {"n": n, "min": _rnd(lo), "max": _rnd(hi)}


def _log_regex(folder, m):
    with open(os.path.join(folder, m["file"]), errors="replace") as f:
        text = f.read()
    found = re.findall(m["regex"], text, re.M)
    if m.get("stat") == "count":
        return {"n": 1, "min": len(found), "max": len(found)}
    vals = [float(str(x[0] if isinstance(x, tuple) else x).replace(",", "")) for x in found]
    return _span(vals)


def _wav_seconds(folder, m):
    with wave.open(os.path.join(folder, m["file"])) as w:
        s = _rnd(w.getnframes() / w.getframerate())
    return {"n": 1, "min": s, "max": s}


def _boardall_diff(folder, m):
    from .boardall_run import witness_diff
    n = witness_diff(os.path.join(folder, m["ref"]), os.path.join(folder, m["file"]))
    return {"n": 1, "min": n, "max": n}


MEASURES = {"boardall_diff": _boardall_diff, "sr_pulses": _sr_pulses, "sr_bitrate": _sr_bitrate, "sr_tones": _sr_tones,
            "json_values": _json_values, "json_hist": _json_hist, "log_regex": _log_regex,
            "wav_seconds": _wav_seconds}


def measure(folder, m):
    return MEASURES[m["kind"]](folder, m)


def limit_verdict(lim, measured):
    lo, hi = lim.get("lo"), lim.get("hi")
    if lo is None and hi is None:
        return "INFO"
    if not measured["n"] or measured["min"] is None:
        return "FAIL"
    ok = (lo is None or measured["min"] >= lo) and (hi is None or measured["max"] <= hi)
    return "PASS" if ok else "FAIL"


# ----------------------------------------------------------------- sigrok-cli

def decode_lines(folder, cap, cli="sigrok-cli"):
    """sigrok-cli's annotations of one capture, normalised: one line each,
    `ss-es decoder: class: "text"`, in stack order then by sample."""
    from .sigrok_cli import _ordered, run_cli
    rows, info = run_cli({"P": cap["P"], "A": cap["A"]}, os.path.join(folder, cap["file"]), cli)
    if info["rc"]:
        raise RuntimeError(f"sigrok-cli exit {info['rc']}: {info['stderr'] or info['unparsed']}")
    ids = [p.split(":")[0] for p in cap["P"].split(",")]
    return [f'{r[0]}-{r[1]} {r[2]}: {r[3]}: "{r[4]}"' for r in _ordered(rows, ids)]


LINE = re.compile(r'^(\d+)-(\d+) ([^:]+): ([^:]+): "(.*)"$')


def capture_verdict(cap, lines):
    """PASS when the texts of the classes the check reads equal what was
    sent, and the number of warning/error annotations is as expected."""
    texts, warns = [], 0
    for ln in lines:
        m = LINE.match(ln)
        if not m:
            continue
        dec, cls, text = m.group(3), m.group(4), m.group(5)
        if "warn" in cls.lower() or "error" in cls.lower():
            warns += 1
        for u in cap["classes"]:
            d, c = u.split("=", 1)
            if d in ("*", dec) and c in ("*", cls):
                texts.append(text)
                break
    ok = texts == cap["want"] and warns == cap.get("warnings", 0)
    return ("PASS" if ok else "FAIL"), texts, warns


def decoders_commit(dirpath):
    """The libsigrokdecode commit of SIGROKDECODE_DIR (a git checkout), or None."""
    if not dirpath:
        return None
    try:
        return subprocess.run(["git", "-C", os.path.dirname(os.path.abspath(dirpath)), "rev-parse",
                               "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def sigrok_version(cli="sigrok-cli"):
    try:
        out = subprocess.run([cli, "--version"], capture_output=True, text=True).stdout
        return out.splitlines()[0].strip() if out.strip() else None
    except OSError:
        return None


# ----------------------------------------------------------------- rendering

def _fmt(x):
    if x is None:
        return "-"
    if isinstance(x, float) and x.is_integer() and abs(x) < 1e15:
        x = int(x)
    if isinstance(x, int):
        return f"{x:,}"
    if isinstance(x, float):
        return f"{x:,.1f}" if abs(x) >= 1000 else f"{x:.4g}"
    return str(x)


def render(w):
    """run.txt, ledger.txt and README.md, all from witness.json."""
    run = "\n".join(w["commands"]) + "\n"
    led = []

    def put(prefix, obj):
        for k in sorted(obj):
            v = obj[k]
            if isinstance(v, dict):
                put(f"{prefix}{k}.", v)
            else:
                led.append(f"{prefix}{k}: {v}")
    put("", w["ledger"])
    ledger = "\n".join(led) + "\n"
    r = [f"# {w['title']}", "", w["summary"], "",
         f"Verdict: **{w['verdict']}**. Re-check: `python3 tools/check_witness.py {w['folder']}` "
         "(add `--control` to also break copies on purpose).", ""]
    if w["captures"]:
        r += ["## Captures (re-decoded by sigrok-cli)", "",
              "| capture | decoder (-P) | classes read | expected | verdict |", "|---|---|---|---|---|"]
        for c in w["captures"]:
            r.append(f"| `{c['file']}` | `{c['P']}` | {', '.join(c['classes'])} | "
                     f"{len(c['want'])} items, {c.get('warnings', 0)} warnings | {c['verdict']} |")
        r.append("")
    if w["limits"]:
        r += ["## Limits next to measured values", "",
              "| parameter | limit | measured (min to max, n) | verdict | source |", "|---|---|---|---|---|"]
        for lm in w["limits"]:
            u = lm.get("unit", "")
            lim = ("none" if lm.get("lo") is None and lm.get("hi") is None else
                   f"{_fmt(lm.get('lo')) if lm.get('lo') is not None else '...'} to "
                   f"{_fmt(lm.get('hi')) if lm.get('hi') is not None else '...'} {u}".strip())
            ms = lm["measured"]
            val = (f"{_fmt(ms['min'])} to {_fmt(ms['max'])}" if ms["min"] != ms["max"]
                   else _fmt(ms["min"]))
            meas = f"{val} {u}".strip() + f", n = {_fmt(ms['n'])}"
            r.append(f"| {lm['param']} | {lim} | {meas} | {lm['verdict']} | {lm['source']} |")
        r.append("")
    if w.get("notes"):
        r += ["## Notes", ""] + [f"- {n}" for n in w["notes"]] + [""]
    r += ["Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, "
          "bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this "
          "page are generated from `witness.json`.", ""]
    return {"run.txt": run, "ledger.txt": ledger, "README.md": "\n".join(r)}


def _write_rendered(folder, w):
    for name, text in render(w).items():
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)


def overall(w):
    vs = [c["verdict"] for c in w["captures"]] + \
         [lm["verdict"] for lm in w["limits"] if lm["verdict"] != "INFO"]
    return "PASS" if vs and all(v == "PASS" for v in vs) else "FAIL"


# ----------------------------------------------------------------- writing

class Witness:
    """Build a witness folder: add the raw files first, then captures and
    limits (measured from those files now), then finish()."""

    def __init__(self, folder, title, summary, ledger, commands=(), notes=(), replace=False):
        self.folder = folder
        if os.path.isdir(folder) and os.listdir(folder):
            if not replace:
                raise FileExistsError(f"{folder} is not empty: a witness is never overwritten")
            shutil.rmtree(folder)
        os.makedirs(folder, exist_ok=True)
        self.w = {"schema": SCHEMA, "title": title, "summary": summary,
                  "folder": "test/board/" + os.path.basename(os.path.normpath(folder)),
                  "ledger": dict(ledger), "commands": list(commands), "captures": [],
                  "limits": [], "notes": list(notes), "verdict": None}

    def path(self, rel):
        p = os.path.join(self.folder, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    def add_file(self, src, rel):
        shutil.copyfile(src, self.path(rel))
        return rel

    def add_text(self, rel, text):
        with open(self.path(rel), "w") as f:
            f.write(text)
        return rel

    def command(self, line):
        self.w["commands"].append(line)

    def note(self, text):
        self.w["notes"].append(text)

    def capture(self, rel, P, A, classes, want, warnings=0, note="", cli="sigrok-cli",
                decode=None):
        """A capture already in the folder: decode it with sigrok-cli now
        (or take `decode`, a list of lines from an earlier sigrok-cli run)."""
        cap = {"file": rel, "P": P, "A": A, "classes": list(classes), "want": list(want),
               "warnings": warnings, "decode": "decode/" + os.path.splitext(os.path.basename(rel))[0]
               + ".txt", "note": note}
        lines = decode if decode is not None else decode_lines(self.folder, cap, cli)
        self.add_text(cap["decode"], "\n".join(lines) + "\n")
        cap["verdict"], cap["got"], cap["warnings_seen"] = capture_verdict(cap, lines)
        self.w["captures"].append(cap)
        return cap

    def limit(self, param, lo=None, hi=None, unit="", source="", measure_spec=None, note=""):
        lm = {"param": param, "lo": lo, "hi": hi, "unit": unit, "source": source,
              "measure": measure_spec, "note": note}
        lm["measured"] = measure(self.folder, measure_spec)
        lm["verdict"] = limit_verdict(lm, lm["measured"])
        self.w["limits"].append(lm)
        return lm

    def finish(self):
        self.w["verdict"] = overall(self.w)
        with open(os.path.join(self.folder, "witness.json"), "w") as f:
            json.dump(self.w, f, indent=1, sort_keys=False)
            f.write("\n")
        _write_rendered(self.folder, self.w)
        write_sums(self.folder)
        return self.w["verdict"]


# ----------------------------------------------------------------- checking

def check(folder, cli="sigrok-cli", decode=True):
    """Return (problems, notes). No problems means the witness holds."""
    problems, notes = [], []
    problems += verify_sums(folder)
    try:
        with open(os.path.join(folder, "witness.json")) as f:
            w = json.load(f)
    except (OSError, ValueError) as e:
        return problems + [f"witness.json unreadable: {e}"], notes
    if w.get("schema") != SCHEMA:
        problems.append(f"schema {w.get('schema')!r}, expected {SCHEMA}")
    for name, text in render(w).items():
        p = os.path.join(folder, name)
        if not os.path.isfile(p) or open(p).read() != text:
            problems.append(f"{name} does not match witness.json")
    for rel in files(folder):
        if rel.endswith(TEXT_EXT):
            text = open(os.path.join(folder, rel), errors="replace").read()
            for pat in PRIVATE:
                if pat.search(text):
                    problems.append(f"{rel}: private path ({pat.pattern})")
    bit = w["ledger"].get("bitstream", {})
    if isinstance(bit, dict) and bit.get("sha256") and not re.fullmatch(r"[0-9a-f]{64}", bit["sha256"]):
        problems.append("ledger bitstream.sha256 is not a SHA-256")
    for lm in w["limits"]:
        try:
            got = measure(folder, lm["measure"])
        except Exception as e:                        # noqa: BLE001 - any failure is a finding
            problems.append(f"limit {lm['param']!r}: cannot measure ({type(e).__name__}: {e})")
            continue
        if got != lm["measured"]:
            problems.append(f"limit {lm['param']!r}: measured {got}, recorded {lm['measured']}")
        v = limit_verdict(lm, got)
        if v != lm["verdict"]:
            problems.append(f"limit {lm['param']!r}: verdict {v}, recorded {lm['verdict']}")
    if w["captures"]:
        want_commit = w["ledger"].get("decoders", {}).get("libsigrokdecode_commit")
        have = decoders_commit(os.environ.get("SIGROKDECODE_DIR"))
        if decode:
            if want_commit and have and have != want_commit:
                problems.append(f"SIGROKDECODE_DIR is at {have}, the witness used {want_commit}")
            elif want_commit and not have:
                notes.append("decoder commit not checked (SIGROKDECODE_DIR is not a git checkout)")
    for cap in w["captures"]:
        dp = os.path.join(folder, cap["decode"])
        rec = open(dp).read().splitlines() if os.path.isfile(dp) else None
        if rec is None:
            problems.append(f"{cap['decode']} missing")
            continue
        lines = rec
        if decode:
            try:
                lines = decode_lines(folder, cap, cli)
            except Exception as e:                    # noqa: BLE001
                problems.append(f"{cap['file']}: sigrok-cli failed ({e})")
                continue
            if lines != rec:
                k = next((i for i in range(max(len(lines), len(rec)))
                          if (lines[i:i + 1] or [None]) != (rec[i:i + 1] or [None])), 0)
                problems.append(f"{cap['file']}: sigrok-cli decode differs from {cap['decode']} "
                                f"at line {k + 1}: {(lines[k:k + 1] or ['(none)'])[0]!r} vs "
                                f"{(rec[k:k + 1] or ['(none)'])[0]!r}")
        v, got, warns = capture_verdict(cap, lines)
        if v != cap["verdict"]:
            problems.append(f"{cap['file']}: verdict {v} from the decode, recorded {cap['verdict']}")
    if not decode and w["captures"]:
        notes.append(f"{len(w['captures'])} captures not re-decoded (no sigrok-cli); verdicts "
                     "recomputed from the recorded decodes")
    v = overall(w)
    if v != w["verdict"]:
        problems.append(f"run verdict {v} from the parts, recorded {w['verdict']}")
    return problems, notes


# ----------------------------------------------------------------- controls

def _rehash(folder, w):
    with open(os.path.join(folder, "witness.json"), "w") as f:
        json.dump(w, f, indent=1)
        f.write("\n")
    _write_rendered(folder, w)
    write_sums(folder)


def _bump_number(text, regex):
    m = re.search(regex, text, re.M)
    if not m:
        return None
    s, e = m.span(1)
    old = m.group(1)
    new = str(int(old.replace(",", "")) + 1) if old.replace(",", "").isdigit() else old + "1"
    return text[:s] + new + text[e:]


def _forge_capture(folder, cap):
    """Invert the samples of the first item the check reads: the payload
    changes. Returns False if there is nothing to break."""
    from .sigrok_cli import CHANNELS, read_sr, write_sr
    lines = open(os.path.join(folder, cap["decode"])).read().splitlines()
    span = None
    for ln in lines:
        m = LINE.match(ln)
        if m and any(u.split("=", 1)[0] in ("*", m.group(3)) and u.split("=", 1)[1] in ("*", m.group(4))
                     for u in cap["classes"]):
            span = int(m.group(1)), int(m.group(2))
            break
    if span is None:
        return False
    p = os.path.join(folder, cap["file"])
    samples, rate = read_sr(p)
    ch = re.search(r"=(\w+)", cap["P"]).group(1)
    bit = 1 << CHANNELS.index(ch)
    a, b = span
    mid = (a + b) // 2
    for i in range(a + (b - a) // 4, mid):
        samples[i] ^= bit
    write_sr(p, samples, rate)
    return True


def controls(folder, cli="sigrok-cli", decode=True):
    """Break copies of the witness on purpose. Returns [(name, failed, first problem)];
    every one must have failed=True."""
    with open(os.path.join(folder, "witness.json")) as f:
        w0 = json.load(f)
    out = []
    tmp = tempfile.mkdtemp(prefix="witness-control-")

    def fresh(name):
        d = os.path.join(tmp, name)
        shutil.copytree(folder, d)
        return d, copy.deepcopy(w0)

    def judge(name, d, prefer=None):
        probs, _ = check(d, cli, decode)
        pick = [p for p in probs if prefer and prefer in p] or probs
        out.append((name, bool(probs), pick[0] if probs else "check PASSED a broken copy"))

    try:
        # 1. a raw file edited, hashes left alone
        d, w = fresh("edited-file")
        raw = ([c["file"] for c in w["captures"]] +
               [lm["measure"]["file"] for lm in w["limits"]] + files(d))[0]
        with open(os.path.join(d, raw), "ab") as f:
            f.write(b"\n")
        judge(f"edited {raw}, SHA256SUMS not redone", d)
        # 2. a verdict flipped, everything re-rendered and re-hashed
        d, w = fresh("flipped-verdict")
        items = [x for x in w["captures"] + w["limits"] if x["verdict"] in ("PASS", "FAIL")]
        if items:
            items[0]["verdict"] = "FAIL" if items[0]["verdict"] == "PASS" else "PASS"
            w["verdict"] = overall(w)
            _rehash(d, w)
            judge("first verdict flipped, files and SHA256SUMS redone", d)
        # 3. a recorded measured value changed, re-hashed
        if w0["limits"]:
            d, w = fresh("changed-number")
            lm = w["limits"][0]
            if lm["measured"]["max"] is not None:
                lm["measured"]["max"] = lm["measured"]["max"] + 1
            else:
                lm["measured"]["n"] += 1
            _rehash(d, w)
            judge(f"recorded value of {lm['param']!r} changed, SHA256SUMS redone", d)
        # 4. the raw number in a log changed, re-hashed (the record no longer matches the log)
        logs = [lm for lm in w0["limits"] if lm["measure"]["kind"] == "log_regex"
                and lm["measure"].get("stat") != "count"]
        if logs:
            d, w = fresh("edited-log")
            m = logs[0]["measure"]
            p = os.path.join(d, m["file"])
            new = _bump_number(open(p).read(), m["regex"])
            if new is not None:
                open(p, "w").write(new)
                write_sums(d)
                judge(f"number in {m['file']} changed, SHA256SUMS redone", d)
        # 5. a capture forged, its decode redone with sigrok-cli, re-hashed
        if w0["captures"] and decode:
            d, w = fresh("forged-capture")
            cap = w["captures"][0]
            if _forge_capture(d, cap):
                lines = decode_lines(d, cap, cli)
                open(os.path.join(d, cap["decode"]), "w").write("\n".join(lines) + "\n")
                write_sums(d)
                judge(f"{cap['file']} forged, decode and SHA256SUMS redone", d,
                      prefer="from the decode")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out
