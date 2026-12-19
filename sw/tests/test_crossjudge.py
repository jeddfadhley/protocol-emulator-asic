"""Cross-vendor-judged round (stranger/CROSSJUDGE-PREREG.md): the kit and
prompts are Round 5's bytes, the sandboxes are Round 5's file lists, the
Docker commands mount only what they should, the reviewers see no seed or
verdict, the programmer sandbox check, the draw and seed rules, the control
gate, the task-review parser, the driver's stop rules, the model-name
reader, and Round 5's own behaviour unchanged. No Docker, Codex or model
session is needed."""

import hashlib
import json
import os
import random
import subprocess
import sys
import tomllib

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
STRANGER = os.path.join(ROOT, "stranger")
sys.path.insert(0, STRANGER)
import crossjudge as CJ  # noqa: E402
import fetch_crossjudge_beacon as FB  # noqa: E402
import judge  # noqa: E402

PY = sys.executable

# Round 5's kit and the two prompts used unchanged (CROSSJUDGE-PREREG.md,
# "What each GPT session sees"): their SHA-256 at Round 5 (last change 6126cf42)
KIT_SHA = {
    "stranger/round5/hidden_template.py": "b36642483be067996cfd83feeb8be7e5e0c99b4de7a198b52d9547abe4c1fac4",
    "stranger/round5/task_template.md": "175e8060d485af37c124f8327f6e35daba22309490d667dd585ace6548f9237d",
    "stranger/round5/selftest.py": "9606b5118b229d762b1f67949c45334e4e68007ef0f53814c01e8cb4d2bc6b5d",
    "stranger/round5/r5common.py": "eb3e1be9b5b8b07a474ba6ffd8eb7c462f5345eabf3fedcaa3f3509475167440",
    "stranger/round5/run_handin.py": "985f0c6098013cdbfe22b427d51f6e965793f33878996b653f9864a314b035dd",
    "stranger/round5/prompt-examiner.txt": "31f5e659e7995186fad0a617531353199d9ef05e5d11b3f4c77d89816752c31a",
    "stranger/round5/prompt-programmer.txt": "ff711ec66f2def3a08551d3f294eb3722abfb1510cfd017c86d022c606e4f49c",
    "stranger/controls.py": "9278d6df5b51ea965b27d3c6551ce8afccb79edae020e8471c7b8319d77b571e",
    "stranger/draw.py": "149f184cf43c14e09bce90c445f28a746abd1551528bade8ade50919695ba956",
}


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()


def files(role, decoder, rnd):
    env = dict(os.environ)
    env.pop("R5_ROUND", None)
    if rnd:
        env["R5_ROUND"] = rnd
    return subprocess.run([PY, os.path.join(STRANGER, "round5.py"), "files", role, decoder],
                          capture_output=True, text=True, check=True, env=env).stdout.split()


def names(path):
    return [ln.split("#")[0].strip() for ln in open(path) if ln.split("#")[0].strip()]


# ----- the kit, the prompts, the sandboxes -----

def test_kit_and_prompts_are_round5_bytes():
    for p, h in KIT_SHA.items():
        assert sha(p) == h, f"{p} changed since Round 5"


@pytest.mark.parametrize("decoder", ["spi", "ir_irmp", "wiegand", "z80"])
def test_examiner_and_programmer_lists_equal_round5(decoder):
    assert files("examiner", decoder, "crossjudge") == files("examiner", decoder, None)
    assert files("programmer", decoder, "crossjudge") == files("programmer", decoder, None)


def test_examiner_sandbox_has_no_firmware_handin_or_judge():
    for decoder in ("spi", "can"):
        for f in files("examiner", decoder, "crossjudge"):
            assert not f.startswith(("sw/programs", "stranger/r5", "stranger/xj")), f
            assert not f.endswith(("handin.py", "attempt.py", "judge.py", ".pasm")), f


def test_reviewers_see_no_seed_hidden_test_or_verdict():
    for role in ("taskreview", "reviewer"):
        for f in files(role, "all", "crossjudge"):
            base = os.path.basename(f)
            assert not base.startswith("beacon"), f
            assert base not in ("hidden.py", "selftest.txt", "control.txt", "attempt.py"), f
            assert "judge1" not in f and "judge2-4" not in f and "verdicts" not in f, f
            assert "/r5/" not in f and "-r5/" not in f, f       # nothing of Round 5's own round


def test_kitreview_reads_the_kit_prompts_and_harness_only():
    import round5 as R5
    assert set(R5.KITREVIEW) <= {"stranger/round5", "stranger/crossjudge", "stranger", "stranger/xvendor", "docs"}
    for d, fs in R5.KITREVIEW.items():
        for f in fs:
            assert f not in ("hidden.py", "TASK.md", "NOTES.md"), f
            if f != "CROSSJUDGE-PREREG.md":            # the pre-registration is added on Sunday
                assert os.path.isfile(os.path.join(ROOT, d, f)), f"{d}/{f} missing"


def test_round5_default_paths_unchanged():
    r = files("reviewer", "all", None)
    assert any(f.startswith("stranger/results-round5/audit-") for f in r)
    assert "stranger/ROUND5-PREREG.md" in r and not any("-xj" in f for f in r)
    t = files("taskreview", "all", None)
    assert "ROUND5-PREREG.md" in t and len([f for f in t if f.endswith("/TASK.md")]) >= 68


def test_shim_points_at_xj(tmp_path):
    env = dict(os.environ, R5_ROUND="crossjudge")
    code = ("import sys, os; sys.path.insert(0, sys.argv[1]); import round5, r5common; "
            "t = r5common.shim('spi'); print(t)")
    base = subprocess.run([PY, "-c", code, STRANGER], capture_output=True, text=True, env=env,
                          check=True).stdout
    assert 'os.path.join(_STR, "r5", "spi", "hidden.py")' in base     # the kit's own shim is Round 5's
    src = open(os.path.join(STRANGER, "round5.py")).read()
    assert 'os.path.join(_STR, "xj", "{decoder}", "hidden.py")' in src


# ----- the Docker commands -----

def test_examiner_docker_mounts_and_codex_args(tmp_path):
    sb, lg = tmp_path / "gpt" / "examiner" / "spi", tmp_path / "gpt-logs" / "examiner-spi"
    cmd = CJ.docker_cmd("examiner", str(sb), str(lg), "xj-t", auth="/x/auth.json")
    m = CJ.mount_specs(cmd)
    assert m == [f"{sb}:{sb}:rw", f"{lg}/out:/out:rw", f"{lg}/codex-home:/home/agent/.codex:rw",
                 "/x/auth.json:/home/agent/.codex/auth.json:ro"]
    i = cmd.index(CJ.IMAGE)
    args = cmd[i + 1:]
    assert "--model" not in args and "-m" not in args and not any("model" in a for a in args)
    assert 'sandbox_mode="workspace-write"' in args and args[-1] == "-"
    assert cmd[cmd.index("--network") + 1] == "chronium-xv-internal"
    assert "--cap-drop" in cmd and "no-new-privileges" in cmd


@pytest.mark.parametrize("role", ["taskreview", "reviewer", "kitreview"])
def test_reviewers_are_read_only(role, tmp_path):
    sb, lg = tmp_path / "gpt" / role / "in", tmp_path / "gpt-logs" / role
    cmd = CJ.docker_cmd(role, str(sb), str(lg), "xj-t", auth="/x/auth.json")
    m = CJ.mount_specs(cmd)
    assert m[0] == f"{sb}:/xj:ro" and len(m) == 4
    args = cmd[cmd.index(CJ.IMAGE) + 1:]
    assert 'sandbox_mode="read-only"' in args and "/xj" in args
    assert f"/out/{CJ.REPORT[role][0]}" in args and not any("model" in a for a in args)
    resume = CJ.codex_args(role, str(sb), resume="t-1")
    assert resume[:4] == ["codex", "exec", "resume", "t-1"] and 'sandbox_mode="read-only"' in resume


def test_no_mount_under_private(tmp_path):
    bad = os.path.join(ROOT, "..", "private", "x")
    with pytest.raises(ValueError):
        CJ.docker_cmd("examiner", bad, str(tmp_path / "lg"), "xj-t", auth="/x/auth.json")


def test_image_settings_name_no_model():
    d = os.path.join(STRANGER, "xvendor")
    cfg = tomllib.load(open(os.path.join(d, "codex-config-crossjudge.toml"), "rb"))
    assert "model" not in cfg and "model_reasoning_effort" not in cfg and "sandbox_mode" not in cfg
    assert cfg["approval_policy"] == "never" and cfg["web_search"] == "disabled"
    assert cfg["sandbox_workspace_write"]["network_access"] is False
    df = open(os.path.join(d, "Dockerfile.crossjudge")).read()
    assert "@openai/codex@0.177.3" in df and "codex-config-crossjudge.toml" in df
    assert "safe.directory" in df and "libirmp.so" in df and " git " in df
    assert CJ.IMAGE == "chronium-crossjudge-codex:0.177.3"


# ----- the programmer sandbox check (rule 1 of the separation) -----

def test_verify_programmer_refuses_extra_files(tmp_path, monkeypatch):
    want = files("programmer", "spi", "crossjudge")
    sb = tmp_path / "sb"
    for f in want + ["PROMPT.txt", "SOURCE.txt", ".harness/sitecustomize.py", ".tmp/x"]:
        p = sb / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    monkeypatch.setattr(CJ, "round5_list", lambda role, d: want)
    monkeypatch.setattr(CJ, "sealed_sums", lambda: {"spi/TASK.md": hashlib.sha256(b"x").hexdigest()})
    assert CJ.verify_programmer("spi", str(sb)) == []
    (sb / "stranger" / "spi").mkdir(parents=True, exist_ok=True)
    (sb / "stranger" / "spi" / "hidden.py").write_text("leak")
    bad = CJ.verify_programmer("spi", str(sb))
    assert any("extra file: stranger/spi/hidden.py" in b for b in bad)
    assert any("examiner file" in b for b in bad)
    (sb / "TASK.md").write_text("changed")
    assert any("differs from the sealed" in b for b in CJ.verify_programmer("spi", str(sb)))


# ----- draw, seed, beacons -----

def test_draw_round_and_rule():
    t = FB.calendar.timegm((2026, 12, 21, 10, 59, 59))
    assert FB.when("draw", t) == (35017012, FB.calendar.timegm((2026, 12, 21, 12, 0, 0)))
    t = FB.calendar.timegm((2026, 12, 21, 11, 0, 1))
    assert FB.when("draw", t)[0] == 35045812
    t = FB.calendar.timegm((2026, 12, 19, 9, 0, 0))     # an early push still waits for 21 Dec
    assert FB.when("draw", t)[0] == 35017012
    t = FB.calendar.timegm((2026, 12, 21, 16, 10, 0))
    assert FB.when("seed", t)[1] == FB.calendar.timegm((2026, 12, 21, 18, 0, 0))


def test_draw_is_reproducible():
    rnd = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff"
    run = lambda: subprocess.run([PY, os.path.join(STRANGER, "draw.py"), "--round", "35017012", "--pool",
                                  os.path.join(STRANGER, "round5.txt"), "--count", "12", rnd],
                                 capture_output=True, text=True, check=True).stdout
    out = run()
    got = [ln.split(". ", 1)[1] for ln in out.splitlines() if ". " in ln]
    assert len(got) == 12 and len(set(got)) == 12 and out == run()
    assert set(got) <= set(names(os.path.join(STRANGER, "round5.txt")))


def test_beacon_needs_two_agreeing_relays(monkeypatch, tmp_path):
    good = json.dumps({"round": 7, "randomness": "ab" * 32, "signature": "cd"})
    other = json.dumps({"round": 7, "randomness": "ef" * 32, "signature": "cd"})
    answers = iter([[good, other, None, None], [good, good, None, None]])
    cur = {}

    def get(relay, rnd):
        if relay == FB.RELAYS[0]:
            cur["a"] = next(answers)
        x = cur["a"][FB.RELAYS.index(relay)]
        if x is None:
            raise OSError("down")
        return x
    monkeypatch.setattr(FB, "get", get)
    monkeypatch.setattr(FB, "round_at", lambda t: 7)
    monkeypatch.setitem(FB.OUT, "seed", str(tmp_path / "beacon.txt"))
    monkeypatch.setattr(FB, "RESULTS", str(tmp_path / "res"))
    slept = []
    assert FB.fetch("seed", 0, sleep=slept.append, now=lambda: 10 ** 10) == 0
    assert open(tmp_path / "beacon.txt").read().strip() == "ab" * 32
    assert FB.RETRY_S in slept                  # the disagreeing first try was waited out


def test_judge_seeds_xj_from_its_own_beacon_only():
    assert judge.beacon_for("r5pwb-xj") == "dry-run"
    if not os.path.exists(os.path.join(STRANGER, "beacon-crossjudge.txt")):
        assert judge.beacon_for("spi-xj") == "dry-run"
    assert judge.beacon_for("spi-r5") != "dry-run" or not os.path.exists(os.path.join(STRANGER, "beacon-round5.txt"))


# ----- the control (part B) -----

def test_control_gate_on_round5_tests():
    ctl = os.path.join(STRANGER, "crossjudge", "control.py")
    r = subprocess.run([PY, ctl, "--hidden", os.path.join(STRANGER, "r5", "spi", "hidden.py")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and r.stdout.rstrip().endswith("CONTROL OK"), r.stdout[-2000:] + r.stderr[-2000:]
    assert r.stdout.count(": rejected: ") == 9
    # a test whose busiest wires the decoder ignores (ieee488's handshake lines) misses it
    r = subprocess.run([PY, ctl, "--hidden", os.path.join(STRANGER, "r5", "ieee488", "hidden.py")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 1 and r.stdout.rstrip().endswith("CONTROL FAILED")


# ----- the task review's verdicts -----

def test_task_verdicts_parser(tmp_path, monkeypatch):
    monkeypatch.setattr(CJ, "names", lambda: ["spi", "can", "i2c", "uart"])
    p = tmp_path / "r.md"
    p.write_text("| decoder | leak | hint | verdict |\n|---|---|---|---|\n| spi | none | none | valid |\n"
                 "| `can` | 'frame' line 3 | none | **invalid** |\n| i2c | none | none | Valid |\n")
    assert CJ.task_verdicts(str(p)) == {"spi": "valid", "can": "invalid", "i2c": "valid", "uart": "unread"}


# ----- the model name from the Codex records -----

def test_session_model_from_rollout(tmp_path):
    d = tmp_path / "codex-home" / "sessions" / "2026" / "12" / "21"
    d.mkdir(parents=True)
    (d / "rollout-x.jsonl").write_text(
        json.dumps({"type": "session_meta", "payload": {"cli_version": "0.177.3"}}) + "\n"
        + json.dumps({"type": "event_msg", "payload": {"type": "thread_settings_applied",
                                                       "thread_settings": {"model": "gpt-x"}}}) + "\n"
        + json.dumps({"type": "turn_context", "payload": {"model": "gpt-x", "effort": "high"}}) + "\n")
    assert CJ.session_model(str(tmp_path)) == ("gpt-x", "high")
    assert CJ.session_model(str(tmp_path / "none"))[0] == "not recorded"


# ----- the driver's stop rules -----

def test_driver_stop_rules(tmp_path, monkeypatch):
    monkeypatch.setenv("XJ_RUN", str(tmp_path))
    monkeypatch.setenv("XJ_CODEX_STUB", "stub")
    import importlib
    import crossjudge_driver as D
    importlib.reload(CJ)
    D = importlib.reload(D)
    monkeypatch.setattr(D.os, "getloadavg", lambda: (1.0, 1.0, 1.0))
    with pytest.raises(SystemExit) as e:
        D.before_launch("x")
    assert e.value.code == 3                       # no GO: nothing starts
    (tmp_path / "GO").write_text("")
    D.before_launch("x", sleep=lambda s: None)     # GO, no pause: starts
    (tmp_path / "PAUSE").write_text("")
    waits = []

    def sleep(s):
        waits.append(s)
        if len(waits) == 3:
            os.remove(tmp_path / "PAUSE")
    D.before_launch("x", sleep=sleep)
    assert len(waits) == 3
    log = open(tmp_path / "driver.log").read()
    assert "pause before x: PAUSE file present" in log and "resume before x" in log
    with pytest.raises(SystemExit) as e:
        D.before_launch("x", now=lambda: D.DEADLINE + 1)
    assert e.value.code == 4                       # no new step after the deadline
    monkeypatch.setattr(D.os, "getloadavg", lambda: (20.0, 1.0, 1.0))
    n = []

    def sleep2(s):
        n.append(s)
        if len(n) == 2:
            monkeypatch.setattr(D.os, "getloadavg", lambda: (2.0, 1.0, 1.0))
    D.before_launch("y", sleep=sleep2)
    assert "load average 20.0 above 12" in open(tmp_path / "driver.log").read()
    importlib.reload(CJ)


def test_scrub_never_touches_gpt_files(tmp_path, monkeypatch):
    import crossjudge_driver as D
    monkeypatch.setattr(D, "ROOT", str(tmp_path))
    home = os.path.expanduser("~")
    for f in ("hidden.py", "TASK.md", "NOTES.md", "review.md", "selftest.txt"):
        (tmp_path / f).write_text(f"path {home}/x\n")
    D.scrub(["hidden.py", "TASK.md", "NOTES.md", "review.md", "selftest.txt"])
    for f in ("hidden.py", "TASK.md", "NOTES.md", "review.md"):
        assert home in (tmp_path / f).read_text()
    assert home not in (tmp_path / "selftest.txt").read_text()


def test_prompts_say_the_final_message_is_the_report():
    for role in ("taskreview", "reviewer", "kitreview"):
        t = open(os.path.join(STRANGER, "crossjudge", f"prompt-{role}.txt")).read()
        assert "Your final message is the report" in t and "cannot write files" in t
    r = open(os.path.join(STRANGER, "crossjudge", "prompt-reviewer.txt")).read()
    assert "LITERAL READING" in r and "-xj/" in r and "results-crossjudge" in r


def test_judges_2_and_4_read_round5s_real_reports(tmp_path, monkeypatch):
    """Round 5's published reports, renamed -r5 -> -xj, must give its published
    results: judge 2 68 of 68; judge 4 fails spi and wiegand. Ubuntu's older
    decoders are report only and must not count."""
    src = os.path.join(ROOT, "stranger", "results-round5", "judge2-4")
    dst = tmp_path / "judge2-4"
    dst.mkdir()
    for n in os.listdir(src):
        (dst / n.replace("-r5", "-xj")).write_text(open(os.path.join(src, n)).read().replace("-r5", "-xj"))
    monkeypatch.setattr(CJ, "RESULTS", str(tmp_path))
    names = sorted(d for d in os.listdir(os.path.join(ROOT, "stranger", "r5"))
                   if os.path.exists(os.path.join(ROOT, "stranger", d + "-r5", "attempt.py"))
                   and d != "r5pwb")
    assert len(names) == 68
    assert [d for d in names if CJ.judge2(d) != "PASS"] == []
    four = {d: CJ.judge4(d) for d in names}
    print({d: v for d, v in four.items() if v != "PASS"})
    assert four["spi"] == four["wiegand"] == "FAIL"
    assert CJ.judge2("nosuch") == CJ.judge4("nosuch") == "-"
