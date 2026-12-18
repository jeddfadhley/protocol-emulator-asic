"""The dry run's stand-in for `docker run ... codex exec` (crossjudge.py, XJ_CODEX_STUB).

    python3 stranger/crossjudge/stub_codex.py <role> <sandbox> <logdir> [--resume <thread>]

No model, no network, no container. It prints the Codex --json events a real
session prints (thread.started, item.completed, turn.completed), writes a
Codex record with a model name into <logdir>/codex-home/sessions/ (so the
model-name reader is exercised) and the session's result:

  examiner    canned files: Round 5's hidden.py, TASK.md and NOTES.md for the
              decoder, from stranger/r5/<decoder>/, into stranger/<decoder>/
  taskreview  <logdir>/out/review-tasks.md: every sheet in tasks/ "valid"
  reviewer    <logdir>/out/review.md: every hand-in "none" / "yes" / "same"
  kitreview   <logdir>/out/kit-review.md: "none found"

XJ_STUB_FAULT=<decoder or role>: that session's first run ends without a
completed turn (a harness fault), so the resume path runs too.
XJ_STUB_STDOUT_ONLY=1: no -o report (a session that wrote no report).
"""
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
MODEL = "stub-no-model"


def emit(e):
    print(json.dumps(e), flush=True)


def main():
    a = sys.argv[1:]
    role, sb, lg = a[:3]
    resume = a[a.index("--resume") + 1] if "--resume" in a else None
    sys.stdin.read() if not resume else None
    key = os.path.basename(sb) if role == "examiner" else role
    tid = resume or f"stub-{key}-{int(time.time() * 1000)}"
    emit({"type": "thread.started", "thread_id": tid})
    day = os.path.join(lg, "codex-home", "sessions", "2026", "12", "21")
    os.makedirs(day, exist_ok=True)
    with open(os.path.join(day, f"rollout-{tid}.jsonl"), "a") as f:
        f.write(json.dumps({"type": "event_msg", "payload": {
            "type": "thread_settings_applied", "thread_id": tid,
            "thread_settings": {"model": MODEL, "reasoning_effort": "stub"}}}) + "\n")
    emit({"type": "turn.started"})
    fault = os.environ.get("XJ_STUB_FAULT")
    if fault in (key, role) and not resume:
        emit({"type": "error", "message": "stub: simulated harness fault"})
        return 1
    if role == "examiner":
        out = os.path.join(sb, "stranger", key)
        src = os.path.join(STR, "r5", key)
        for f in ("hidden.py", "TASK.md", "NOTES.md"):
            if os.path.exists(os.path.join(src, f)):
                shutil.copyfile(os.path.join(src, f), os.path.join(out, f))
        with open(os.path.join(out, "scratch.txt"), "w") as f:
            f.write("stub scratch file (not copied back)\n")
        emit({"type": "item.completed", "item": {"id": "item_0", "type": "command_execution",
                                                 "command": f"python3 stranger/kit/selftest.py stranger/{key}/hidden.py",
                                                 "aggregated_output": "SELFTEST OK\n", "exit_code": 0}})
        emit({"type": "item.completed", "item": {"id": "item_1", "type": "file_change",
                                                 "changes": [{"path": os.path.join(out, "hidden.py"), "kind": "add"}]}})
        text = f"EXAMINER {key}: SELFTEST OK | broken: (stub)"
        report = "final.txt"
    elif role == "taskreview":
        rows = sorted(d for d in os.listdir(os.path.join(sb, "tasks")) if os.path.isdir(os.path.join(sb, "tasks", d)))
        text = ("| decoder | leak | hint | verdict |\n|---|---|---|---|\n"
                + "".join(f"| {d} | none | none | valid |\n" for d in rows)
                + f"\nNo invalid sheets.\n\nTASKREVIEW: {len(rows)} sheets, 0 invalid.")
        report = "review-tasks.md"
    elif role == "reviewer":
        rows = sorted(d for d in os.listdir(os.path.join(sb, "stranger")) if d.endswith("-xj"))
        text = ("| decoder | host help | firmware signals | literal reading | audit |\n|---|---|---|---|---|\n"
                + "".join(f"| {d} | none | yes | same | none |\n" for d in rows)
                + f"\nREVIEW: {len(rows)} decoders, 0 host help, 0 breaches.")
        report = "review.md"
    else:
        text = "1. none found\n2. none found\n3. none found\n4. none found\n\nKITREVIEW: 0 high, 0 medium, 0 low."
        report = "kit-review.md"
    emit({"type": "item.completed", "item": {"id": "item_9", "type": "agent_message", "text": text}})
    if os.environ.get("XJ_STUB_STDOUT_ONLY") != "1":
        with open(os.path.join(lg, "out", report), "w") as f:
            f.write(text + "\n")
    emit({"type": "turn.completed", "usage": {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
