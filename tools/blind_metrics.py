#!/usr/bin/env python3
"""Three metrics for the blind (stranger) rounds, mined from records only.

    python3 tools/blind_metrics.py refresh   # re-mine the records into stranger/metrics/
    python3 tools/blind_metrics.py write     # write stranger/METRICS.md from them
    python3 tools/blind_metrics.py check     # exit 1 if stranger/METRICS.md is stale
    python3 tools/blind_metrics.py candidates  # print limit-like lines from every NOTES.md

No model session is started. The inputs are:

1. Judge strictness. The blind-controls CI artifact (run 48421981714, kept in
   stranger/metrics/controls-run-48421981714/), and the examiners' hidden-test
   self-tests: stranger/rx/<decoder>/selftest.txt (receive round, main) and
   stranger/r5/<decoder>/selftest.txt (Round 5, branch stranger-round5).
2. Cost to a newcomer. The programmer sessions' transcripts: stranger/transcripts*/
   (tests 1 and 2, the sweep, Rounds 3, 4 and 5, the receive round, all in the repository),
   and, when present on this machine, the cross-vendor phase A harness logs
   (~/stranger-xvp-a-logs/<decoder>/transcript.codex.jsonl; the path run_xvendor.sh writes). `refresh`
   writes one row per session to stranger/metrics/sessions.tsv; rounds whose logs are
   not on this machine keep their rows from the committed file.
3. Real limits. A fixed list of quotes from NOTES.md files and results pages; `write`
   checks that each quote is still in its source, word for word (whitespace folded).
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import statistics
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
S = os.path.join(ROOT, "stranger")
MET = os.path.join(S, "metrics")
SESS = os.path.join(MET, "sessions.tsv")
CTL_RUN = "48421981714"
CTL = os.path.join(MET, f"controls-run-{CTL_RUN}")
OUT = os.path.join(S, "METRICS.md")
R5 = "origin/stranger-round5"
HOME = os.path.expanduser("~")

# Rounds whose programmer transcripts are in the repository (main).
REPO_ROUNDS = [
    ("test 1", "transcripts", "*.jsonl"),
    ("test 2", "transcripts2", "*.jsonl"),
    ("sweep", "transcripts-sweep", "*.jsonl"),
    ("round 3", "transcripts-round3", "*.jsonl"),
    ("round 4", "transcripts-round4", "*.jsonl"),
    ("receive", "transcripts-receive", "programmer-*.jsonl"),
    ("round 5", "transcripts-round5", "programmer-*.jsonl"),
]
# Rounds whose logs live only on the machine that ran them (paths from the round scripts).
PRIVATE_ROUNDS = [
    ("cross-vendor A", os.path.join(HOME, "stranger-xvp-a-logs"), "transcript.codex.jsonl"),
]
ROUND_ORDER = ["test 1", "test 2", "sweep", "round 3", "round 4", "receive", "round 5",
               "cross-vendor A"]

# Published SIGSTOP pauses that froze a round's sessions (UTC). Sources:
# stranger/RECEIVE-RESULTS.md deviations 4 and 5; ROUND5-DEVIATIONS.md sections 1 and 3
# (branch stranger-round5). A frozen session's wall time is counted without them.
PAUSES = {
    "receive": [("2026-12-10T18:58:00", "2026-12-10T19:11:53"),
                ("2026-12-10T19:51:01", "2026-12-10T19:57:27"),
                ("2026-12-10T20:00:20", "2026-12-10T20:01:17"),
                ("2026-12-10T20:02:46", "2026-12-10T20:03:21"),
                ("2026-12-11T09:58:18", "2026-12-11T12:50:31")],
    "round 5": [("2026-12-10T08:45:49", "2026-12-10T19:57:27"),
                ("2026-12-10T20:00:20", "2026-12-10T20:01:17")],
}

PY = re.compile(r"(^|[\s;&|(`'\"/])python3?(\.\d+)?\b")


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)


def paused_minutes(rnd, a, b):
    tot = 0.0
    for p, q in PAUSES.get(rnd, []):
        lo, hi = max(a, ts(p)), min(b, ts(q))
        if hi > lo:
            tot += (hi - lo).total_seconds()
    return tot / 60


def mine_claude(path, rnd):
    """One Claude Code stream-json transcript -> counts."""
    bash = runs = turns = results = 0
    first = last = None
    for line in open(path, encoding="utf-8"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        t = d.get("written_at") or d.get("timestamp")
        if t:
            t = ts(t)
            first = first or t
            last = t
        if d.get("type") == "assistant":
            for c in d["message"].get("content", []):
                if c.get("type") == "tool_use" and c.get("name") == "Bash":
                    bash += 1
                    if PY.search(c["input"].get("command", "")):
                        runs += 1
        elif d.get("type") == "result":
            results += 1
            turns += d.get("num_turns") or 0
    wall = (last - first).total_seconds() / 60
    pz = paused_minutes(rnd, first, last)
    return dict(commands=bash, runs=runs, turns=turns, results=results,
                wall_min=round(wall, 1), paused_min=round(pz, 1), minutes=round(wall - pz, 1))


def mine_codex(path, rnd):
    """One Codex exec --json transcript (cross-vendor round) -> counts. No turn count:
    Codex records one turn per prompt, which is not comparable with Claude Code's."""
    cmds = runs = 0
    for line in open(path, encoding="utf-8"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        it = d.get("item") or {}
        if d.get("type") == "item.completed" and it.get("type") == "command_execution":
            cmds += 1
            if PY.search(it.get("command", "")):
                runs += 1
    tt = open(os.path.join(os.path.dirname(path), "times.txt")).read().split()
    a, b = ts(tt[1]), ts(tt[4])
    wall = (b - a).total_seconds() / 60
    pz = paused_minutes(rnd, a, b)
    return dict(commands=cmds, runs=runs, turns="", results=1,
                wall_min=round(wall, 1), paused_min=round(pz, 1), minutes=round(wall - pz, 1))


COLS = ["round", "decoder", "agent", "commands", "runs", "turns", "results",
        "wall_min", "paused_min", "minutes", "source"]


def read_sessions():
    rows = []
    if os.path.exists(SESS):
        lines = open(SESS).read().splitlines()
        hdr = lines[0].split("\t")
        for l in lines[1:]:
            rows.append(dict(zip(hdr, l.split("\t"))))
    return rows


def refresh_sessions():
    old = read_sessions()
    rows = []
    for rnd, d, pat in REPO_ROUNDS:
        for p in sorted(glob.glob(os.path.join(S, d, pat))):
            name = os.path.basename(p)[:-6].replace("programmer-", "")
            r = mine_claude(p, rnd)
            rows.append(dict(round=rnd, decoder=name, agent="claude-opus-5-5",
                             source=os.path.relpath(p, ROOT), **r))
    for rnd, d, fn in PRIVATE_ROUNDS:
        ps = sorted(glob.glob(os.path.join(d, "*", fn)))
        if not ps:
            kept = [r for r in old if r["round"] == rnd]
            rows += kept
            print(f"{rnd}: no logs on this machine; kept {len(kept)} committed rows", file=sys.stderr)
            continue
        for p in ps:
            name = os.path.basename(os.path.dirname(p))
            r = mine_codex(p, rnd) if fn.endswith(".codex.jsonl") else mine_claude(p, rnd)
            agent = "claude-opus-5-5"
            if fn.endswith(".codex.jsonl"):
                h = json.loads(open(p).readline())
                agent = f"{h.get('model')} (Codex {h.get('codex')})"
            rows.append(dict(round=rnd, decoder=name, agent=agent,
                             source="~" + p[len(HOME):], **r))
    os.makedirs(MET, exist_ok=True)
    with open(SESS, "w") as f:
        f.write("\t".join(COLS) + "\n")
        for r in rows:
            f.write("\t".join(str(r[c]) for c in COLS) + "\n")
    print(f"wrote {os.path.relpath(SESS, ROOT)}: {len(rows)} sessions", file=sys.stderr)


def refresh_controls():
    """Download the blind-controls artifact once (gh CLI) and keep its JSON files."""
    if os.path.isdir(CTL):
        return
    tmp = os.path.join(MET, ".dl")
    subprocess.run(["gh", "run", "download", CTL_RUN, "-R", "jeddfadhley/protocol-emulator-asic",
                    "-n", "controls-report", "-D", tmp], check=True)
    os.makedirs(CTL)
    shutil.copy(os.path.join(tmp, "controls-summary.json"), CTL)
    for p in glob.glob(os.path.join(tmp, "up", "*.controls.json")):
        shutil.copy(p, CTL)
    shutil.rmtree(tmp)


# ---------------------------------------------------------------- metric 1

def _v(c):
    """As stranger/controls.py: PASS only if every judge that ran said PASS."""
    js = [c[j]["verdict"] for j in ("standin", "sigrok_cli") if j in c]
    return "PASS" if js and all(v == "PASS" for v in js) else "FAIL"


ROUND_NAMES = {"test1": "test 1", "test2": "test 2", "sweep": "sweep", "round3": "round 3"}


def controls_by_round():
    recs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(CTL, "*.controls.json")))]
    out = {}
    for r in recs:
        k = ROUND_NAMES[r["round"]]
        o = out.setdefault(k, dict(attempts=0, clean_pass=0, wire=0, wire_rej=0, wire_ign=0,
                                   wire_out=0, wire_skip=0, prog=0, prog_rej=0, prog_nov=0,
                                   prog_timing=0, prog_ident=0, prog_vals=0, refused=0))
        o["attempts"] += 1
        o["clean_pass"] += all(v["verdict"] == "PASS" for v in r["clean"].values())
        for c in r["controls"]:
            if c.get("skipped"):
                o["wire_skip"] += 1
                continue
            o["wire"] += 1
            if _v(c) == "FAIL":
                o["wire_rej"] += 1
            elif c.get("decoder_output_changed"):
                o["wire_out"] += 1
            else:
                o["wire_ign"] += 1
        o["refused"] += r.get("programs_refused_by_assembler", 0)
        for c in r.get("programs", []):
            o["prog"] += 1
            o["prog_nov"] += bool(c.get("no_verdict"))
            if _v(c) == "FAIL":
                o["prog_rej"] += 1
            else:
                cl = (c.get("wires") or {}).get("class")
                o["prog_timing" if cl == "timing" else "prog_ident" if cl == "identical"
                  else "prog_vals"] += 1
    # Cross-check against the run's own summary.
    Sm = json.load(open(os.path.join(CTL, "controls-summary.json")))
    tot = lambda k: sum(o[k] for o in out.values())
    assert (tot("attempts"), tot("wire"), tot("wire_rej"), tot("prog"), tot("prog_rej")) == \
        (Sm["attempts"], Sm["wire"], Sm["wire_failed"], Sm["program"], Sm["program_failed"]), \
        "per-round counts do not add up to controls-summary.json"
    return out


def git_show(ref, path):
    r = subprocess.run(["git", "-C", ROOT, "show", f"{ref}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def git_ls(ref, path):
    r = subprocess.run(["git", "-C", ROOT, "ls-tree", "--name-only", f"{ref}", path + "/"],
                       capture_output=True, text=True)
    return [os.path.basename(x) for x in r.stdout.split()] if r.returncode == 0 else []


def selftest_counts(texts):
    """texts: {decoder: selftest.txt}. Counts every '(must FAIL)' and '(must PASS)' line."""
    o = dict(decoders=0, ok=0, fail_n=0, fail_ok=0, pass_n=0, pass_ok=0, kinds={})
    for name, t in sorted(texts.items()):
        o["decoders"] += 1
        o["ok"] += t.strip().splitlines()[-1].strip() == "SELFTEST OK"
        for l in t.splitlines():
            m = re.match(r"(\S+)\s+selftest-\d+ (.*?) \(must (FAIL|PASS)\)", l)
            if not m:
                continue
            good = m.group(1) == "ok"
            if m.group(3) == "FAIL":
                o["fail_n"] += 1
                o["fail_ok"] += good
                k = m.group(2).split()[0]
                k = {"broken": "wrong firmware written by the examiner",
                     "idle": "idle line", "swapped": "another set's messages"}.get(k, k)
                o["kinds"][k] = o["kinds"].get(k, 0) + 1
            else:
                o["pass_n"] += 1
                o["pass_ok"] += good
    return o


def _rx_names(sums):
    """Decoder names whose selftest.txt is pinned in stranger/rx/<sums>."""
    p = os.path.join(S, "rx", sums)
    if not os.path.exists(p):
        return set()
    return {l.split()[1].split("/")[0] for l in open(p) if l.strip().endswith("/selftest.txt")}


def receive_selftests(sums="SHA256SUMS"):
    """Self-tests of one round in stranger/rx/: the receive round (SHA256SUMS) or
    phase B of the cross-vendor round (SHA256SUMS-xvendor-b), which share the folder."""
    names = _rx_names(sums)
    t = {}
    for p in sorted(glob.glob(os.path.join(S, "rx", "*", "selftest.txt"))):
        n = os.path.basename(os.path.dirname(p))
        if n != "example_uart_rx" and n in names:
            t[n] = open(p).read()
    return t


def round5_selftests():
    names = git_show(R5, "stranger/round5.txt")
    if names is None:
        return None
    t = {}
    for n in [x for x in names.split() if x and not x.startswith("#")]:
        s = git_show(R5, f"stranger/r5/{n}/selftest.txt")
        if s:
            t[n] = s
    return t


def round5_dryrun():
    s = git_show(R5, "stranger/results-round5-dryrun/dryrun-controls.txt")
    if s is None:
        return None
    cheats = [l for l in s.splitlines() if l.startswith("cheat:")]
    m = re.search(r"one-number mutants: (\d+) of (\d+) rejected", s)
    return dict(cheats=len(cheats), cheats_rej=sum(": FAIL" in l for l in cheats),
                mut_rej=int(m.group(1)), mut=int(m.group(2)))


# ---------------------------------------------------------------- metric 3

# (round, decoder, limit as the record states it, source ref, source path, quote).
# ref "main" is the working tree; any other ref is read with git show.
LIMITS = [
    ("test 1", "lfast", "a TX FIFO fed by the host runs dry over SPI",
     "main", "stranger/README.md",
     "lfast passes up to +100 clocks per access and fails from +150"),
    ("test 1", "lfast", "the judge's decoder, not the sender",
     "main", "stranger/lfast/NOTES.md",
     "about 0.55 % of random frames cannot be read by the sigrok decoder, whatever the transmitter does"),
    ("test 2", "flexray", "a TX FIFO fed by the host runs dry over SPI",
     "main", "stranger/README.md",
     "FlexRay passes at +50 and fails from +100"),
    ("sweep", "dcf77", "SPI host timing at a declared 10 kHz chip clock",
     "main", "docs/blind-controls.md",
     "dcf77 declares a 10 kHz chip clock, at which SPI host timing makes it miss the first minute marker"),
    ("sweep", "dcf77", "simulation speed set the chip clock",
     "main", "stranger/dcf77/NOTES.md",
     "At 50 MHz that is 3e9 clocks, which the Python model cannot simulate in a session"),
    ("round 4", "ir_irmp", "a check byte made on the host",
     "main", "stranger/ROUND4-RESULTS.md",
     "pass with host help on the stand-in (the host forms NEC's inverted command byte)"),
    ("receive", "ir_rc5", "the test's clock budget",
     "main", "stranger/RECEIVE-RESULTS.md",
     "RC-5 frames repeat every 64 bit times, so 7 frames at the slow corner fill 39.4 M of the 40 M clock budget"),
    ("round 5", "usb_signalling", "64-word program page",
     R5, "stranger/usb_signalling-r5/NOTES.md",
     "The 64-word page limit was the real constraint: the first draft was 69 words."),
    ("round 5", "ir_irmp", "64-word program page",
     R5, "stranger/ir_irmp-r5/NOTES.md",
     "My first version was 65 words; I shared the stop burst between frame and repeat code to fit 64."),
    ("round 5", "spdif", "host write speed",
     R5, "stranger/spdif-r5/NOTES.md",
     "at 300 clocks per single write (1200 clocks a frame, against 1042 on the wire) the host cannot keep up."),
    ("round 5", "flexray", "one CRC polynomial per engine",
     R5, "stranger/flexray-r5/NOTES.md",
     "Two CRCs with different polynomials in one frame need two engines."),
    ("round 5", "jitter", "side-set is always driven",
     R5, "stranger/jitter-r5/NOTES.md",
     "So two engines cannot share SIG through side-set"),
    ("round 5", "avr_pdi", "inputs 8-14 cannot read the chip's own outputs",
     R5, "stranger/avr_pdi-r5/NOTES.md",
     "read `ui_in`, not our own `uo_out`, so an engine cannot watch PDI_CLK on pin 8"),
    ("round 5", "avr_pdi", "an opcode table on the host (reviewer)",
     R5, "stranger/results-round5/review.md",
     "is a table from instruction name to the PDI opcode"),
    ("round 5", "stepper_motor", "delay field shrinks with side-set",
     R5, "stranger/stepper_motor-r5/NOTES.md",
     "With `.side_set 1` the delay maximum is 15."),
    ("round 5", "jtag", "clock rate chosen from the instruction timing",
     R5, "stranger/jtag-r5/NOTES.md",
     "The period is at least 6 clocks (120 ns, 8.33 MHz, at most 10 MHz)."),
    ("round 5", "ook", "the host library's polling bound",
     R5, "stranger/ook-r5/NOTES.md",
     "That is too short for a 1 kbit/s protocol"),
    ("round 6 (board)", "37 earlier attempts", "host link speed on the board",
     "main", "stranger/ROUND6-BOARD-RESULTS.md",
     "Each read from the board took 16 ms on the Mac. The dry run had modelled 1 ms."),
]


def fold(s):
    return re.sub(r"\s+", " ", s)


def source_text(ref, path):
    if ref == "main":
        p = os.path.join(ROOT, path)
        return open(p).read() if os.path.exists(p) else None
    return git_show(ref, path)


def checked_limits():
    out = []
    for rnd, dec, lim, ref, path, q in LIMITS:
        t = source_text(ref, path)
        if t is None:
            out.append((rnd, dec, lim, ref, path, q, "source not available"))
        elif fold(q) not in fold(t):
            raise SystemExit(f"quote not found in {ref}:{path}: {q!r}")
        else:
            out.append((rnd, dec, lim, ref, path, q, "ok"))
    return out


CAND = re.compile(r"(maximum|fastest|keep up|too (fast|slow)|run[s]? dry|refill|page limit|"
                  r"cannot|does not fit|at most \d|limit (is|was)|host help|MHz|kbit|kHz)", re.I)


def candidates():
    files = [("main", os.path.relpath(p, ROOT)) for p in
             sorted(glob.glob(os.path.join(S, "*", "NOTES.md")) +
                    glob.glob(os.path.join(S, "rx", "*", "NOTES.md")))]
    files += [(R5, f"stranger/{n}/NOTES.md") for n in git_ls(R5, "stranger") if n.endswith("-r5")]
    for ref, path in files:
        t = source_text(ref, path) or ""
        for i, l in enumerate(t.splitlines(), 1):
            if CAND.search(l):
                print(f"{ref}:{path}:{i}: {l.strip()[:200]}")


# ---------------------------------------------------------------- the page

def med_range(xs, nd=0):
    xs = [float(x) for x in xs if x not in ("", None)]
    if not xs:
        return "-"
    f = (lambda v: f"{v:.{nd}f}")
    return f"{f(statistics.median(xs))} ({f(min(xs))}-{f(max(xs))})"


def page():
    L = []
    w = L.append
    w("**DRAFT — not linked from the write-up.**")
    w("")
    w("# Blind rounds: judge strictness, cost to a newcomer, limits found")
    w("")
    w("This page is generated by [tools/blind_metrics.py](../tools/blind_metrics.py) from records "
      "already kept. No model session was run for it. Rerun: `python3 tools/blind_metrics.py write`.")
    w("")
    # ---- 1
    w("## 1. How often the judges reject a wrong signal")
    w("")
    w("A judge is only worth something if it fails wrong input. Two kinds of record test that. "
      "The blind controls corrupt a passing trace or its firmware on purpose. "
      "The examiners' self-tests run their hidden test on signals that must fail.")
    w("")
    cb = controls_by_round()
    w(f"**Blind controls** ([docs/blind-controls.md](../docs/blind-controls.md), CI run "
      f"[{CTL_RUN}](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/{CTL_RUN}); "
      f"its per-decoder files are kept in [metrics/controls-run-{CTL_RUN}/](metrics/controls-run-{CTL_RUN}/)). "
      "A control is rejected if either judge says FAIL. Exact counts.")
    w("")
    w("| round | passes tested | clean replay passes | wire faults rejected | accepted: decoder ignored the fault | accepted: change outside the judged class | firmware changes rejected | accepted: timing only | accepted: wires identical | accepted: values changed |")
    w("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    T = {}
    for k in ["test 1", "test 2", "sweep", "round 3"]:
        o = cb[k]
        for kk, v in o.items():
            T[kk] = T.get(kk, 0) + v
        w(f"| {k} | {o['attempts']} | {o['clean_pass']} | {o['wire_rej']} of {o['wire']} | {o['wire_ign']} | "
          f"{o['wire_out']} | {o['prog_rej']} of {o['prog']} | {o['prog_timing']} | {o['prog_ident']} | {o['prog_vals']} |")
    w(f"| **all** | {T['attempts']} | {T['clean_pass']} | **{T['wire_rej']} of {T['wire']}** | {T['wire_ign']} | "
      f"{T['wire_out']} | **{T['prog_rej']} of {T['prog']}** | {T['prog_timing']} | {T['prog_ident']} | {T['prog_vals']} |")
    w("")
    w(f"{T['wire_skip']} planned wire faults could not be placed. "
      f"{T['prog_nov']} rejected firmware changes gave no verdict within the time limit and count as rejected. "
      f"{T['refused']} drawn firmware changes did not assemble and were not run. "
      "Why each accepted control passed is listed in "
      "[docs/blind-controls-results.md](../docs/blind-controls-results.md).")
    w("")
    rx = selftest_counts(receive_selftests())
    xvb = receive_selftests("SHA256SUMS-xvendor-b")
    xvb = selftest_counts(xvb) if xvb else None
    r5t = round5_selftests()
    r5 = selftest_counts(r5t) if r5t is not None else None
    w("**Hidden-test self-tests.** Before a task sheet was sealed, its examiner's hidden test had to "
      "pass the examiner's good signals and fail every wrong one. A sheet that failed its self-test "
      "was not used. So every count below is 100 % by construction. What the counts show is how many "
      "wrong inputs each hidden test was shown. Exact counts.")
    w("")
    w("| round | decoders | self-tests OK | wrong inputs run (must FAIL) | failed | not failed | kinds of wrong input | good inputs run (must PASS) | passed |")
    w("|---|---:|---:|---:|---:|---:|---|---:|---:|")
    for name, o, src in [("receive", rx, "stranger/rx/&lt;decoder&gt;/selftest.txt"),
                         ("cross-vendor B", xvb, "stranger/rx/&lt;decoder&gt;/selftest.txt"),
                         ("round 5", r5, f"stranger/r5/&lt;decoder&gt;/selftest.txt on branch `stranger-round5`")]:
        if o is None:
            w(f"| {name} | no data (branch not fetched) | | | | | | | |")
            continue
        kinds = "; ".join(f"{k} {v}" for k, v in sorted(o["kinds"].items(), key=lambda x: -x[1]))
        w(f"| {name} | {o['decoders']} | {o['ok']} | {o['fail_n']} | {o['fail_ok']} | "
          f"{o['fail_n'] - o['fail_ok']} | {kinds} | {o['pass_n']} | {o['pass_ok']} |")
    w("")
    w("Sources: receive, `stranger/rx/<decoder>/selftest.txt` for the decoders pinned in `stranger/rx/SHA256SUMS` "
      "(the organiser's `example_uart_rx` left out). Cross-vendor phase B, the same folder, for the decoders "
      "pinned in `stranger/rx/SHA256SUMS-xvendor-b`. "
      "Round 5, `stranger/r5/<decoder>/selftest.txt` on branch `stranger-round5`, for the decoders in "
      "`stranger/round5.txt` (the practice decoder `r5pwb` left out). "
      "The receive round's good inputs include each examiner's timing corners.")
    w("")
    dr = round5_dryrun()
    if dr:
        w(f"Round 5's dry run also ran controls on its practice decoder, which is not a blind protocol "
          f"(`results-round5-dryrun/dryrun-controls.txt` on `stranger-round5`). "
          f"{dr['cheats_rej']} of {dr['cheats']} host cheats were rejected. "
          f"{dr['mut_rej']} of {dr['mut']} one-number firmware changes were rejected.")
        w("")
    w("**Rounds with no data.** Blind controls exist only for the 60 passes above. Round 4, the receive "
      "round and the cross-vendor round have none. Round 5's controls ran separately, under their own "
      "sealed rule, and are reported in [ROUND5-CONTROLS-RESULTS.md](ROUND5-CONTROLS-RESULTS.md), "
      "not in this table. Tests 1 and 2, the sweep and Rounds 3 and 4 had no hidden test, "
      "so they have no self-tests. This page does not count real hand-ins that a judge failed. "
      "Each round's results page grades those.")
    w("")
    # ---- 2
    rows = read_sessions()
    w("## 2. What a hand-in cost the programmer session")
    w("")
    w("Each blind hand-in came from one fresh session. The table counts what that session did before it "
      "handed in. Source: one row per session in [metrics/sessions.tsv](metrics/sessions.tsv), "
      "mined from the session transcripts.")
    w("")
    w("| round | sessions | tool runs, median (range) | shell commands | turns | minutes | transcripts |")
    w("|---|---:|---|---|---|---|---|")
    have = set()
    for rnd in ROUND_ORDER:
        rr = [r for r in rows if r["round"] == rnd]
        if not rr:
            w(f"| {rnd} | no data | | | | | |")
            continue
        have.add(rnd)
        where = {"cross-vendor A": "harness logs on the machine that ran it (`~/stranger-xvp-a-logs/`), not in the repo"}
        src = where.get(rnd, "`" + os.path.dirname(rr[0]["source"]) + "/`")
        turns = med_range([r["turns"] for r in rr]) if rr[0]["turns"] != "" else "not comparable"
        w(f"| {rnd} | {len(rr)} | {med_range([r['runs'] for r in rr])} | {med_range([r['commands'] for r in rr])} | "
          f"{turns} | {med_range([r['minutes'] for r in rr], 1)} | {src} |")
    allc = [r for r in rows if r["agent"] == "claude-opus-5-5"]
    w(f"| **all Claude sessions** | {len(allc)} | {med_range([r['runs'] for r in allc])} | "
      f"{med_range([r['commands'] for r in allc])} | {med_range([r['turns'] for r in allc])} | "
      f"{med_range([r['minutes'] for r in allc], 1)} | |")
    w("")
    multi = [f"{r['round']} {r['decoder']}" for r in rows if r["results"] not in ("", "1", "0")]
    froze = [f"{r['round']} {r['decoder']} ({r['paused_min']} min)" for r in rows
             if r["paused_min"] not in ("", "0.0", "0")]
    w("What each column counts:")
    w("")
    w("- **Tool runs**: shell commands that start Python. Every run of the assembler, the reference "
      "model, the judge kit or the session's own check script goes through Python. A command that runs "
      "two of them counts once, and a Python one-liner that only reads a file counts too. So this is an "
      "approximate count of simulator and assembler runs, not an exact one.")
    w("- **Shell commands**: every shell command the session ran, exact.")
    w("- **Turns**: the `num_turns` that Claude Code records for each session, exact. Codex records one "
      "turn per prompt, so the cross-vendor row has none.")
    w("- **Minutes**: wall time from the session's first record to its last, exact to the second. "
      "Time when the organiser froze the sessions (SIGSTOP) is taken out. The pauses are published in "
      "RECEIVE-RESULTS.md (deviations 4 and 5) and ROUND5-DEVIATIONS.md (sections 1 and 3).")
    w("")
    w(f"Sessions frozen by a pause, with the time taken out: {', '.join(froze) or 'none'}. "
      f"Sessions with more than one final result, where Claude Code resumed after a background command "
      f"finished: {', '.join(multi) or 'none'}. Their minutes include the wait.")
    w("")
    w("Every session is counted, whatever its grade. Test 1 includes swim, which was not judged. "
      "The sweep includes the six attempts that were not counted. "
      "The cross-vendor round (GPT through Codex) is still being judged. Its row is cost only. "
      "The cross-vendor round has no transcripts in the repository yet, so its rows "
      "can be recomputed only on the machine that holds the logs. "
      "Every round that wrote firmware has a row. Round 6 wrote none: it reran earlier hand-ins on a board.")
    w("")
    # ---- 3
    w("## 3. Limits the programmers and reviewers found")
    w("")
    w("Each row quotes its source word for word. The script fails if a quote is no longer there. "
      "Most hand-ins state no limit, and those are not listed. The list was chosen by reading the "
      "records; `python3 tools/blind_metrics.py candidates` prints every limit-like line for a fuller check.")
    w("")
    w("| round | decoder | limit | the record says | source |")
    w("|---|---|---|---|---|")
    for rnd, dec, lim, ref, path, q, st in checked_limits():
        src = path if ref == "main" else f"{path} on `{ref.split('/')[-1]}`"
        qq = q.replace("|", "\\|")
        w(f"| {rnd} | {dec} | {lim} | \"{qq}\" | {src}{'' if st == 'ok' else ' (' + st + ')'} |")
    w("")
    w("Three kinds of limit recur. A host that feeds data during a frame is too slow over SPI or the board "
      "link (lfast, flexray, dcf77, spdif, Round 6). The 64-word program page and the shorter delay field "
      "with side-set shape the firmware. Some limits belong to the test rig, not the chip: the Python "
      "model's speed, the clock budget and the host library's polling bound.")
    w("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["refresh", "write", "check", "candidates", "print"], nargs="?",
                    default="print")
    a = ap.parse_args()
    if a.cmd == "refresh":
        refresh_controls()
        refresh_sessions()
    elif a.cmd == "candidates":
        candidates()
    elif a.cmd == "write":
        open(OUT, "w").write(page())
        print(f"wrote {os.path.relpath(OUT, ROOT)}", file=sys.stderr)
    elif a.cmd == "check":
        if open(OUT).read() != page():
            print("stranger/METRICS.md is stale: run tools/blind_metrics.py write", file=sys.stderr)
            sys.exit(1)
    else:
        print(page())


if __name__ == "__main__":
    main()
