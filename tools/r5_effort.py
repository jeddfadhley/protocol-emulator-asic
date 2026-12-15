#!/usr/bin/env python3
"""Round 5 effort to program: what each blind programmer session spent before it handed
in, and how big the program it handed in is. Records only; no session is started.

    python3 tools/r5_effort.py          # writes stranger/ROUND5-EFFORT.md
    python3 tools/r5_effort.py check    # exit 1 if the page is stale

Sources:
- stranger/transcripts-round5/programmer-<decoder>.jsonl (68 sessions): shell commands,
  turns, minutes, tokens and list-price cost, mined as tools/r5_sessions.py and
  tools/blind_metrics.py do.
- stranger/<decoder>-r5/*.pasm: the hand-in's programs, assembled with sw/pemu/asm.py
  (the assembler behind `python3 -m pemu.asm`); size is the number of 16-bit words.
- stranger/ROUND5-RESULTS.md: the grade of each hand-in.

Model runs. The transcripts record every shell command, not every run of the model, so
the true number of model runs is not recorded. Two counts of commands are made:
- model commands: shell commands that start Python and run the reference model. That is
  (a) the kit's runner (python ... run_handin.py); (b) inline Python that names the
  runner, the model or its bench (ModelBench, r5common, pemu.bench, pemu.model, Core();
  (c) a Python script whose text does, or that imports one that does (two levels). A
  script's text is the latest the transcript shows (Write and Edit calls, `cat > x.py`
  heredocs), else the file of that name in the hand-in folder. A command counts once
  however often it runs the model (a loop, a check script with several message sets).
- Python commands: shell commands that start Python at all (METRICS.md's "tool runs"):
  the model commands, the assembler, generators and one-line edits.
"""
import glob
import json
import os
import re
import statistics
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "sw"))
from blind_metrics import mine_claude  # noqa: E402
from r5_sessions import session  # noqa: E402
from pemu.asm import assemble_file  # noqa: E402

S = os.path.join(ROOT, "stranger")
T = os.path.join(S, "transcripts-round5")
OUT = os.path.join(S, "ROUND5-EFFORT.md")
PY = re.compile(r"(^|[\s;&|(`'\"/])python3?(\.\d+)?\b")           # as tools/blind_metrics.py
RUNNER = re.compile(r"python3?(\.\d+)?\s+(-\w+\s+)*\S*run_handin\.py")
INLINE = re.compile(r"ModelBench|r5common|pemu\.bench|pemu\.model\b(?!\.py)|\bCore\(|run_handin\.py['\"]")
TEXT = re.compile(r"run_handin|ModelBench|r5common|pemu\.bench|pemu\.model|\bCore\(")
SCRIPT = re.compile(r"python3?(?:\.\d+)?\s+(?:-[uBOI]+\s+)*([^\s;|&<>'\"]+\.py)\b")
HEREDOC = re.compile(r"cat\s*>+\s*(\S+\.py)\s*<<-?\s*['\"]?(\w+)['\"]?\n(.*?)\n\2", re.S)
IMPORT = re.compile(r"\b(?:import|from)\s+([A-Za-z_]\w*)")
GRADES = ["pass", "pass with host help", "fail"]


def grades():
    """decoder -> grade, from the Verdicts table of ROUND5-RESULTS.md."""
    g = {}
    for line in open(os.path.join(S, "ROUND5-RESULTS.md"), encoding="utf-8"):
        m = re.match(r"\| (\S+) \| .* \| \*\*([a-z ]+)\*\* \|$", line.strip())
        if m:
            g[m.group(1)] = m.group(2)
    return g


def model_commands(path, name):
    """(model commands, Python commands whose script text is not in the records)."""
    final = {os.path.basename(f): open(f, encoding="utf-8").read()
             for f in glob.glob(os.path.join(S, name + "-r5", "*.py"))
             if os.path.basename(f) != "attempt.py"}     # attempt.py is the judge's glue
    seen = {}

    def text_of(base):
        return seen.get(base, final.get(base))

    def runs_model(text, depth=0):
        if TEXT.search(text):
            return True
        if depth < 2:
            for m in IMPORT.finditer(text):
                t = text_of(m.group(1) + ".py")
                if t and runs_model(t, depth + 1):
                    return True
        return False

    n = unknown = 0
    for line in open(path, encoding="utf-8"):
        d = json.loads(line)
        if d.get("type") != "assistant":
            continue
        for c in d["message"].get("content", []):
            if c.get("type") != "tool_use":
                continue
            i = c["input"]
            fp = i.get("file_path", "")
            if c["name"] == "Write" and fp.endswith(".py"):
                seen[os.path.basename(fp)] = i["content"]
            elif c["name"] == "Edit" and fp.endswith(".py"):
                t = text_of(os.path.basename(fp))
                if t is not None:
                    seen[os.path.basename(fp)] = t.replace(i["old_string"], i["new_string"])
            if c["name"] != "Bash":
                continue
            cmd = i.get("command", "")
            for m in HEREDOC.finditer(cmd):
                seen[os.path.basename(m.group(1))] = m.group(3)
            if not PY.search(cmd):
                continue
            inline = HEREDOC.sub("", cmd)
            texts = [text_of(os.path.basename(s)) for s in SCRIPT.findall(cmd)]
            if (RUNNER.search(cmd) or INLINE.search(inline) or runs_model(inline)
                    or any(t and runs_model(t) for t in texts)):
                n += 1
            elif None in texts:
                unknown += 1
    return n, unknown


def programs(name):
    """[(file, words)] for every .pasm in the hand-in folder."""
    ps = sorted(glob.glob(os.path.join(S, name + "-r5", "*.pasm")))
    return [(os.path.basename(p), len(assemble_file(p))) for p in ps]


def rows():
    g = grades()
    out = []
    for p in sorted(glob.glob(os.path.join(T, "programmer-*.jsonl"))):
        name = os.path.basename(p)[len("programmer-"):-len(".jsonl")]
        s = session(p)
        m = mine_claude(p, "round 5")
        progs = programs(name)
        model, unknown = model_commands(p, name)
        assert unknown == 0, f"{name}: a Python script's text is not in the records"
        out.append(dict(decoder=name, grade=g[name], model=model, python=m["runs"],
                        shell=m["commands"], turns=s["turns"], results=s["results"],
                        minutes=s["minutes"], paused=s["paused"], tin=s["tin"], tout=s["tout"],
                        cost=s["cost"], progs=progs, nprogs=len(progs),
                        words=sum(w for _, w in progs)))
    assert len(out) == 68 and all(r["progs"] for r in out), "expected 68 hand-ins, each with a program"
    return out


def num(v, kind):
    if kind == "usd":
        return f"{v:.2f}"
    if kind == "min":
        return f"{v:.1f}"
    return f"{v:,.1f}" if v != int(v) else f"{int(v):,}"


MEASURES = [("model commands", "model", "n"), ("Python commands", "python", "n"),
            ("shell commands", "shell", "n"), ("turns", "turns", "n"),
            ("minutes", "minutes", "min"), ("input tokens", "tin", "n"),
            ("output tokens", "tout", "n"), ("cost (USD, list)", "cost", "usd"),
            ("program words", "words", "n")]


def cell(rr, key, kind):
    v = [r[key] for r in rr]
    if len(v) == 1:
        return num(v[0], kind)
    return f"{num(statistics.median(v), kind)} ({num(min(v), kind)}-{num(max(v), kind)})"


def page():
    R = rows()
    groups = [("all", R)] + [(g, [r for r in R if r["grade"] == g]) for g in GRADES]
    assert sum(len(rr) for _, rr in groups[1:]) == len(R)
    L = []
    w = L.append
    w("# Round 5: effort to program")
    w("")
    w("Generated by `tools/r5_effort.py` from records already kept: the 68 programmer transcripts "
      "in [transcripts-round5/](transcripts-round5/), the hand-in folders (`<decoder>-r5/`) and the "
      "grades in [ROUND5-RESULTS.md](ROUND5-RESULTS.md). No session was run for it. "
      "Rerun: `python3 tools/r5_effort.py`.")
    w("")
    w("Each hand-in came from one fresh session (model `claude-opus-5-5`) that had the manual, a "
      "one-page task sheet, the assembler, the reference model and a runner, and no decoder or "
      "judge. The table says what that session spent before it handed in, and the size of what "
      "it handed in.")
    w("")
    w("## Median and range")
    w("")
    w("Median (minimum-maximum). A group of one shows its value.")
    w("")
    w("| measure | " + " | ".join(f"{g} ({len(rr)})" for g, rr in groups) + " |")
    w("|---|" + "---|" * len(groups))
    for label, key, kind in MEASURES:
        w(f"| {label} | " + " | ".join(cell(rr, key, kind) for _, rr in groups) + " |")
    w("")
    tot = sum(r["cost"] for r in R)
    w(f"The 68 sessions together: ${tot:,.2f} list, {sum(r['minutes'] for r in R) / 60:.1f} session-hours, "
      f"{sum(r['words'] for r in R):,} program words in {sum(r['nprogs'] for r in R)} programs.")
    w("")
    w("## Method")
    w("")
    w("- **Model runs are not recorded exactly.** The transcripts record every shell command, not "
      "every run of the model, so a count of commands stands in. A *model command* is a shell "
      "command that runs the reference model: the kit's runner "
      "(`python3 stranger/kit/run_handin.py`, kept as [round5/run_handin.py](round5/run_handin.py)), "
      "or Python code or a script that names the runner or the model's bench, directly or through "
      "a script it imports. The session's own check scripts are read from the transcript to "
      "decide this; every one was found. A command counts once however often it runs the model "
      "(a loop, or a check script with several message sets), so the number of model runs is at "
      "least this count.")
    w("- **Python commands** are shell commands that start Python at all ([METRICS.md](METRICS.md) "
      "calls them tool runs): the model commands, the assembler, generators and one-line edits.")
    w("- **Shell commands** and **turns**: every Bash tool call, and Claude Code's `num_turns` "
      "summed over the session's results. Exact.")
    w("- **Minutes**: first transcript record to last, with the organiser's SIGSTOP pauses taken "
      "out (ROUND5-DEVIATIONS.md sections 1 and 3). A session that waited for a background "
      "command includes the wait. This is session time, not a person's working time.")
    w("- **Tokens and cost**: as in [ROUND5-SESSIONS.md](ROUND5-SESSIONS.md). Input tokens include "
      "cache reads and writes. Cost is Claude Code's `total_cost_usd` at list price; the plan is "
      "a subscription.")
    w("- **Program words**: every `.pasm` file in the hand-in folder, assembled with "
      "`sw/pemu/asm.py` (`python3 -m pemu.asm`), summed. One word is one 16-bit instruction; "
      "padding and unreachable words the source contains are counted. An engine holds 512 words. "
      "Host code (`handin.py`) is not counted.")
    w("- **Grades** are those of ROUND5-RESULTS.md. Both fails passed the model and sigrok judges "
      "and failed on the RTL for a reset strap only the model bench applied (deviation 8), so the "
      "fail column describes two ordinary sessions, not two hard ones.")
    w("")
    w("## Limits")
    w("")
    w("- Every programmer was the same AI model. The numbers say nothing about a human's effort.")
    w("- The examiner sessions that wrote the task sheets and hidden tests are not counted here "
      "(ROUND5-SESSIONS.md has them).")
    w("- Two of 68 failed, so the pass/fail split cannot show whether failing costs more.")
    w("")
    w("## Every hand-in")
    w("")
    w("| decoder | grade | model commands | Python commands | shell commands | turns | minutes | "
      "input tokens | output tokens | cost (USD, list) | programs | program words |")
    w("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in R:
        words = f"{r['words']}" + (f" ({' + '.join(str(x) for _, x in r['progs'])})" if r["nprogs"] > 1 else "")
        w(f"| {r['decoder']} | {r['grade']} | {r['model']} | {r['python']} | {r['shell']} | {r['turns']} | "
          f"{r['minutes']} | {r['tin']:,} | {r['tout']:,} | {r['cost']:.2f} | {r['nprogs']} | {words} |")
    w("")
    return "\n".join(L)


if __name__ == "__main__":
    text = page()
    if sys.argv[1:] == ["check"]:
        sys.exit(0 if os.path.exists(OUT) and open(OUT).read() == text else 1)
    open(OUT, "w").write(text)
    print(f"wrote {os.path.relpath(OUT, ROOT)}", file=sys.stderr)
