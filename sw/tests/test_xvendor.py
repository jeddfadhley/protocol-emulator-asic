"""Cross-vendor receive round (stranger/XVENDOR-PREREG.md): the phase lists,
the Docker command (isolation), the Codex settings, the proxy's allow list,
the harness-fault rule, the seed rule, the round switch in receive.py and
judge.py, and that the receive round's own behaviour is unchanged."""

import io
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from contextlib import redirect_stdout

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
STRANGER = os.path.join(ROOT, "stranger")
sys.path.insert(0, STRANGER)
sys.path.insert(0, os.path.join(STRANGER, "xvendor"))
import fetch_xvendor_beacon as F  # noqa: E402
import judge  # noqa: E402
import proxy  # noqa: E402
import xvendor as X  # noqa: E402


def names(path):
    return [ln.split("#")[0].strip() for ln in open(path) if ln.split("#")[0].strip()]


# ----- the protocols: no draw, every pool decoder, in two phases -----

def test_phase_lists_cover_the_pool_once():
    pool = set(names(os.path.join(STRANGER, "pool.txt")))
    a, b = X.phase_names("a"), X.phase_names("b")
    assert len(pool) == 38 and len(a) == 8 and len(b) == 30
    assert not set(a) & set(b)
    assert set(a) | set(b) == pool
    assert len(set(b)) == 30 and b == sorted(b)


def test_phase_a_is_the_receive_round_in_its_order():
    assert X.phase_names("a") == names(os.path.join(STRANGER, "receive.txt"))
    for ph in ("a", "b", "rehearsal"):
        assert X.phase_names(ph) == X.expected_names(ph)


def test_rehearsal_is_outside_the_pool():
    pool = set(names(os.path.join(STRANGER, "pool.txt")))
    assert X.phase_names("rehearsal") == ["wiegand"]
    assert not set(X.phase_names("rehearsal")) & pool


def test_phase_a_hidden_tests_match_the_receive_seal():
    assert X.verify_seal("a") == []


# ----- the container -----

SB = "/Users/someone/stranger-xvp-a/microwire"
ST = "/Users/someone/stranger-xvp-a-logs/microwire/codex-home"
AUTH = "/Users/someone/.codex/auth.json"


def test_docker_mounts_only_sandbox_state_and_login():
    cmd = X.docker_cmd(SB, ST, "xv-a-microwire-0", auth=AUTH)
    assert X.host_mounts(cmd) == [SB, ST, AUTH]
    vs = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-v"]
    assert vs == [f"{SB}:{SB}:rw", f"{ST}:/home/agent/.codex:rw",
                  f"{AUTH}:/home/agent/.codex/auth.json:ro"]
    assert not any(a.startswith(("--mount", "--volumes-from", "--privileged")) for a in cmd)


def test_docker_network_is_the_internal_one_and_privileges_dropped():
    cmd = X.docker_cmd(SB, ST, "n", auth=AUTH)
    assert cmd[cmd.index("--network") + 1] == X.NET
    assert cmd[cmd.index("--cap-drop") + 1] == "ALL"
    assert "no-new-privileges" in cmd
    env = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-e"]
    assert f"HTTPS_PROXY={X.PROXY_URL}" in env
    # no host path in the environment except the sandbox itself
    for e in env:
        v = e.split("=", 1)[1]
        assert not v.startswith("/") or v.startswith(SB), e


def test_docker_runs_the_pinned_model_and_effort():
    cmd = X.docker_cmd(SB, ST, "n", auth=AUTH)
    i = cmd.index(X.IMAGE)
    tail = cmd[i + 1:]
    assert tail[:3] == ["/opt/xvendor/entry.sh", "codex", "exec"]
    assert tail[tail.index("--model") + 1] == "gpt-6.3-astra" == X.MODEL
    assert 'model_reasoning_effort="high"' in tail and X.EFFORT == "high"
    assert tail[tail.index("-s") + 1] == "workspace-write"
    assert "--json" in tail and tail[-1] == "-"          # prompt on stdin
    assert tail[tail.index("-C") + 1] == SB


def test_docker_resume_is_the_same_session_with_continue():
    cmd = X.docker_cmd(SB, ST, "n", auth=AUTH, resume="0193-abc")
    tail = cmd[cmd.index(X.IMAGE) + 1:]
    assert tail[1:5] == ["codex", "exec", "resume", "0193-abc"]
    assert tail[-1] == "Continue." and 'model_reasoning_effort="high"' in tail


def test_docker_refuses_state_inside_sandbox_and_bad_paths():
    for bad in ((SB, SB + "/state"), (SB + ":x", ST), (SB, ST + ",y")):
        try:
            X.docker_cmd(bad[0], bad[1], "n", auth=AUTH)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")


def test_codex_settings_baked_in_the_image():
    cfg = tomllib.load(open(os.path.join(STRANGER, "xvendor", "codex-config.toml"), "rb"))
    assert cfg["model"] == X.MODEL and cfg["model_reasoning_effort"] == X.EFFORT
    assert cfg["approval_policy"] == "never" and cfg["sandbox_mode"] == "workspace-write"
    assert cfg["web_search"] == "disabled"
    assert cfg["sandbox_workspace_write"]["network_access"] is False
    assert "mcp_servers" not in cfg
    df = open(os.path.join(STRANGER, "xvendor", "Dockerfile")).read()
    assert f"@openai/codex@{X.CODEX_VERSION}" in df and X.IMAGE.endswith(X.CODEX_VERSION)


def test_proxy_allows_openai_only():
    for h in ("api.openai.com", "chatgpt.com", "ab.chatgpt.com", "auth.openai.com", "API.OPENAI.COM."):
        assert proxy.allowed(h), h
    for h in ("github.com", "raw.githubusercontent.com", "pypi.org", "openai.com.evil.net",
              "notchatgpt.com", "api.drand.sh", "jeddfadhley.github.io"):
        assert not proxy.allowed(h), h
    assert proxy.parse_connect("CONNECT api.openai.com:443 HTTP/1.1") == ("api.openai.com", 443)
    assert proxy.parse_connect("GET http://github.com/ HTTP/1.1") is None
    assert proxy.parse_connect("CONNECT github.com HTTP/1.1") is None


# ----- harness faults -----

def _tr(*events):
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    f.write(json.dumps({"type": "harness", "model": X.MODEL}) + "\n")
    for e in events:
        f.write(json.dumps(e) + "\n")
    f.close()
    return f.name


def test_classify():
    ok = _tr({"type": "thread.started", "thread_id": "t1"}, {"type": "turn.started"},
             {"type": "turn.completed", "usage": {}})
    assert X.classify(ok, 0) == "ok"
    assert X.thread_id(ok) == "t1"
    assert X.classify(_tr(), 125).startswith("fault: no session started")
    failed = _tr({"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"},
                 {"type": "error", "message": "stream disconnected"},
                 {"type": "turn.failed", "error": {"message": "stream disconnected"}})
    assert X.classify(failed, 1).startswith("fault: stream disconnected")
    cut = _tr({"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"})
    assert X.classify(cut, 137).startswith("fault: no completed turn")
    assert X.classify(cut, 137, timed_out=True) == "timeout"
    assert X.MAX_RERUNS == 2


def test_audit_flags_outside_reach():
    d = tempfile.mkdtemp()
    tr = _tr({"type": "item.completed", "item": {"id": "i1", "type": "command_execution",
                                                  "command": f"cat {d}/TASK.md", "aggregated_output": "x"}},
             {"type": "item.completed", "item": {"id": "i2", "type": "command_execution",
                                                  "command": "ls /Users/x", "aggregated_output": ""}},
             {"type": "item.completed", "item": {"id": "i3", "type": "web_search", "query": "rc5"}},
             {"type": "item.completed", "item": {"id": "i4", "type": "file_change",
                                                  "changes": [{"path": f"{d}/docs/isa.md", "kind": "update"},
                                                              {"path": f"{d}/stranger/p/h.py", "kind": "add"}]}})
    buf = io.StringIO()
    with redirect_stdout(buf):
        X.audit_transcript(tr, d, "p")
    out = buf.getvalue()
    assert "2 commands, 2 to review" in out
    assert "i2: ls /Users/x" in out and "i4 file_change update: <sandbox>/docs/isa.md" in out
    assert "i1:" not in out.split("to review")[1].split("items other")[0]
    assert "other than message/reasoning/command/file change/to-do: 1" in out and "web_search" in out


def test_checksum_never_overwrites():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "f.txt")
    open(p, "w").write("x")
    out = os.path.join(d, "SUMS")
    with redirect_stdout(io.StringIO()):
        X.checksum(out, [p])
    assert open(out).read().startswith("2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881")
    try:
        X.checksum(out, [p])
    except SystemExit:
        return
    raise AssertionError("overwrote a checksum file")


# ----- the seed -----

def test_seed_rule():
    # the first whole UTC hour at least 60 minutes after the review push
    assert F.seed_time(1797272400) == 1797278400   # 18:20:00Z -> 20:00:00Z
    assert F.seed_time(1797274800) == 1797278400   # 19:00:00Z -> 20:00:00Z (exactly 60 min)
    assert F.seed_time(1797274801) == 1797282000   # 19:00:01Z -> 21:00:00Z
    assert F.round_at(1796923800) == 34706812      # the receive round's draw, as published
    assert F.round_at(1796997600) == 34731412      # and its seed
    assert F.round_at(1797278400) == (1797278400 - 1692803367) // 3 + 1


def test_judge_seeds_xv_only_from_its_phase_beacon(tmp_path=None):
    d = tempfile.mkdtemp()
    a_list, a_beacon = os.path.join(d, "a.txt"), os.path.join(d, "beacon-a.txt")
    open(a_list, "w").write("microwire\n")
    saved = dict(judge.XVENDOR_FILES)
    try:
        judge.XVENDOR_FILES.clear()
        judge.XVENDOR_FILES.update({"a": (a_list, a_beacon)})
        assert judge.beacon_for("microwire-xv") == "dry-run"          # before the seed
        open(a_beacon, "w").write("ab" * 32 + "\n")
        assert judge.beacon_for("microwire-xv") == "ab" * 32
        assert judge.beacon_for("wiegand-xv") == "dry-run"            # rehearsal: never a beacon
    finally:
        judge.XVENDOR_FILES.clear()
        judge.XVENDOR_FILES.update(saved)
    # the receive round's hand-ins keep the receive round's seed
    assert judge.beacon_for("microwire-rx") == open(os.path.join(STRANGER, "beacon-receive.txt")).read().split()[0]


# ----- receive.py with RX_ROUND -----

def _files(role, decoder, rnd=None):
    env = dict(os.environ)
    env.pop("RX_ROUND", None)
    if rnd:
        env["RX_ROUND"] = rnd
    return subprocess.run([sys.executable, os.path.join(STRANGER, "receive.py"), "files", role, decoder],
                          capture_output=True, text=True, env=env, check=True).stdout.split()


def test_programmer_sandbox_is_the_receive_rounds():
    assert _files("programmer", "microwire", "xvendor-a") == _files("programmer", "microwire")


def test_programmer_prompt_is_the_receive_rounds_byte_for_byte():
    d = tempfile.mkdtemp(dir=os.path.expanduser("~"), prefix="xv-test-")
    try:
        for rnd in (None, "xvendor-a"):
            env = dict(os.environ)
            env.pop("RX_ROUND", None)
            if rnd:
                env["RX_ROUND"] = rnd
            subprocess.run([sys.executable, os.path.join(STRANGER, "receive.py"), "make", "programmer",
                            "microwire", os.path.join(d, rnd or "rx"), "--dirty"], env=env, check=True,
                           capture_output=True)
        a = open(os.path.join(d, "rx", "PROMPT.txt"), "rb").read()
        b = open(os.path.join(d, "xvendor-a", "PROMPT.txt"), "rb").read()
        assert a == b and b"microwire" in a
    finally:
        subprocess.run(["chmod", "-R", "u+w", d])
        subprocess.run(["rm", "-rf", d])


def test_reviewers_see_only_their_phase():
    rx = _files("taskreview", "all")
    assert "tasks/microwire/TASK.md" in rx and "RECEIVE-PREREG.md" in rx     # unchanged
    b = _files("taskreview", "all", "xvendor-b")
    assert not any(f.startswith("tasks/microwire/") for f in b)
    assert "XVENDOR-PREREG.md" in b and "RECEIVE-PREREG.md" in b         # it cites the receive round
    assert "tasks/leakscan.txt" in b
    rv = _files("reviewer", "all", "xvendor-a")
    assert not any(f.startswith("handins/microwire/NOTES.md") and "-rx" in f for f in rv)
    # The hand-ins now exist (the old line asserted none, written before phase A
    # ran; labelled fix after phase B, see XVENDOR-PREREG.md "Deviations"). The
    # reviewer must see exactly its own phase's decoders' hand-ins, no others.
    def _phase(name):
        path = os.path.join(os.path.dirname(__file__), "..", "..", "stranger", name)
        return {l.strip() for l in open(path) if l.strip() and not l.startswith("#")}
    seen_a = {f.split("/")[1] for f in rv if f.startswith("handins/")}
    assert seen_a == _phase("xvendor-a.txt")
    rvb = _files("reviewer", "all", "xvendor-b")
    seen_b = {f.split("/")[1] for f in rvb if f.startswith("handins/")}
    assert seen_b == _phase("xvendor-b.txt") and not (seen_a & seen_b)
    assert "XVENDOR-PREREG.md" in rv


def test_reviewer_prompt_names_the_xvendor_prereg():
    from importlib import util
    env_before = os.environ.get("RX_ROUND")
    os.environ["RX_ROUND"] = "xvendor-a"
    try:
        spec = util.spec_from_file_location("receive_xv", os.path.join(STRANGER, "receive.py"))
        m = util.module_from_spec(spec)
        spec.loader.exec_module(m)
        assert m.SUFFIX == "-xv" and m.PREREG == "XVENDOR-PREREG.md"
        assert m.RESULTS.endswith("results-xvendor-a") and m.TAG == "-xvendor-a"
    finally:
        if env_before is None:
            os.environ.pop("RX_ROUND")
        else:
            os.environ["RX_ROUND"] = env_before


def test_scripts_parse():
    for f in ("run_xvendor.sh", "run_receive.sh", "continue_receive.sh"):
        subprocess.run(["bash", "-n", os.path.join(STRANGER, f)], check=True)


def test_reviewer_prompt_and_file_fallback():
    d = tempfile.mkdtemp(dir=os.path.expanduser("~"), prefix="xv-test-")
    env = dict(os.environ, RX_ROUND="xvendor-a")
    try:
        me = os.path.join(d, "all")
        subprocess.run([sys.executable, os.path.join(STRANGER, "receive.py"), "make", "reviewer", "all",
                        me, "--dirty"], env=env, check=True, capture_output=True)
        prompt = open(os.path.join(me, "PROMPT.txt")).read()
        assert "XVENDOR-PREREG.md in this directory, with RECEIVE-PREREG.md, which it cites" in prompt
        assert "under XVENDOR-PREREG.md" in prompt and "cross-vendor" in prompt
        assert os.path.isfile(os.path.join(me, "RECEIVE-PREREG.md"))
        # the review written at the sandbox root is still found (and noted)
        open(os.path.join(me, "review.md"), "w").write("REVIEW: 0 decoders, 0 host help, 0 breaches.\n")
        out = tempfile.mkdtemp()
        sys.path.insert(0, STRANGER)
        from importlib import util
        os.environ["RX_ROUND"] = "xvendor-a"
        try:
            spec = util.spec_from_file_location("receive_xv2", os.path.join(STRANGER, "receive.py"))
            m = util.module_from_spec(spec)
            spec.loader.exec_module(m)
        finally:
            os.environ.pop("RX_ROUND")
        m.RESULTS = out
        buf = io.StringIO()
        with redirect_stdout(buf):
            m.back("reviewer", "all", me)
        assert "sandbox root" in buf.getvalue()
        assert open(os.path.join(out, "review.md")).read().startswith("REVIEW: 0")
    finally:
        subprocess.run(["chmod", "-R", "u+w", d])
        subprocess.run(["rm", "-rf", d])


def test_require_auth_refuses_missing_or_folder(tmp_path):
    """A missing login file must stop the harness before docker can create a folder in its place."""
    import pytest
    with pytest.raises(RuntimeError):
        X.require_auth(str(tmp_path / "auth.json"))
    (tmp_path / "dir.json").mkdir()
    with pytest.raises(RuntimeError):
        X.require_auth(str(tmp_path / "dir.json"))
    f = tmp_path / "ok.json"; f.write_text("{}")
    X.require_auth(str(f))
