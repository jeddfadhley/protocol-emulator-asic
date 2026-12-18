#!/usr/bin/env python3
"""Follow the README and the write-up's "Check it yourself" literally, as a judge on a clean machine.

The commands and the expected output are read from the markdown, so the docs
and this test cannot drift apart:

  "Native tools first" line             install commands for this OS (README.md, or test/README.md it links)
  README.md "Try it in two minutes"     numbered steps; inline `commands`
  test/README.md "First five minutes"   the same, in full (the README's section until 18 Dec)
  docs/writeup.md "Check it yourself"   the "Once" setup command, then the table:
                                        Run / You should see / "(N s|min)" in Check

Every command runs in ONE shell session, in document order, so `cd` and
`. .venv/bin/activate` carry over exactly as they would in a judge's terminal.
A step fails if its exit code is non-zero, its output lacks the documented
text, or it takes much longer than stated (limit = max(3 x stated, stated + 30 s)).

  python3 tools/readme_literal.py plan            # print the extracted steps
  python3 tools/readme_literal.py run [--shell zsh] [--skip-install] [--skip 'judges 3']

Uses only the standard library (it runs before anything is installed).
"""
import argparse
import json
import os
import platform
import re
import shlex
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
CODE = re.compile(r"`([^`]+)`")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def section(text, heading):
    m = re.search(rf"^##+ {re.escape(heading)}\s*$", text, re.M)
    if not m:
        sys.exit(f"heading '{heading}' not found")
    rest = text[m.end():]
    end = re.search(r"^##+ ", rest, re.M)
    return rest[:end.start()] if end else rest


def stated_seconds(s):
    m = re.search(r"\((\d+)\s*(s|sec|min|minutes?)\)", s)
    if not m:
        return None
    n = int(m.group(1))
    return n * 60 if m.group(2).startswith("min") else n


def is_command(code):
    return bool(re.match(r"(cd |python3? |\./|\(cd |pip |\. )", code))


def install_steps(readme):
    """README 'Native tools first: macOS `brew ...`; Ubuntu `sudo apt ...`, plus OSS CAD Suite'."""
    # The README links its native-tools line to test/README.md ("Running the checks locally"); follow the link.
    line = next((l for t in (readme, read("test/README.md")) for l in t.splitlines() if l.startswith("Native tools first")), None)
    if line is None:
        sys.exit("neither README.md nor test/README.md has a 'Native tools first' line")
    steps = []
    osname = "macOS" if platform.system() == "Darwin" else "Ubuntu"
    m = re.search(rf"{osname} `([^`]+)`", line)
    if not m:
        sys.exit(f"README 'Native tools first' names no {osname} command")
    cmd = m.group(1)
    # A judge answers apt's "Do you want to continue? [Y/n]"; CI has no terminal.
    run = f"yes | {cmd}" if cmd.startswith("sudo apt") else cmd
    steps.append(dict(src="README Native tools", cmd=cmd, run=run, expect=None, stated=None))
    if osname == "Ubuntu" and "OSS CAD Suite" in line:
        steps.append(dict(src="README Native tools", cmd="(OSS CAD Suite on PATH)", run=None,
                          expect=None, stated=None, special="oss-cad-suite"))
    return steps


def five_minutes(readme, heading="First five minutes"):
    sec = section(readme, heading)
    steps = []
    for item in re.findall(r"^\d+\.\s+(.*)$", sec, re.M):
        url = re.search(r"\]\((https?://[^)]+)\)", item)
        codes = list(CODE.finditer(item))
        cmds = [c for c in codes if is_command(c.group(1))]
        if not cmds and url:
            steps.append(dict(src="README 5 min", cmd=url.group(1), run=None, expect="HTTP 200",
                              stated=None, special="url"))
            continue
        if any(c.group(1).startswith("import ") for c in codes):
            # on the demo board: check the files it names exist and define what it calls
            call = next(c.group(1) for c in codes if c.group(1).startswith("import "))
            steps.append(dict(src="README 5 min", cmd=call, run=None, expect=None, stated=None,
                              special="board", links=re.findall(r"\]\(([^)#]+)\)", item)))
            continue
        for i, c in enumerate(cmds):
            prose = item[c.end(): cmds[i + 1].start() if i + 1 < len(cmds) else len(item)]
            n = re.search(r"prints the (\d+) program words", prose)
            if n:
                expect = dict(hexwords=int(n.group(1)))
            else:
                tok = CODE.search(prose)
                expect = tok.group(1) if tok else None
            steps.append(dict(src="README 5 min", cmd=c.group(1), run=c.group(1), expect=expect,
                              stated=stated_seconds(prose) or 60))
    return steps


def judges(md):
    sec = section(md, "Check it yourself")
    steps = []
    once = next((l for l in sec.splitlines() if l.startswith("Once")), None)
    if once:
        cmd = CODE.findall(once)[-1]
        steps.append(dict(src="judges setup", cmd=cmd, run=cmd, expect=None, stated=None,
                          root=True))
    rows = [l for l in sec.splitlines() if l.startswith("|")]
    head = [h.strip() for h in rows[0].strip("|").split("|")]
    ci, ri, ei = head.index("Check"), head.index("Run"), head.index("You should see")
    for row in rows[2:]:
        cells = [c.strip() for c in row.strip("|").split("|")]
        run, exp = CODE.search(cells[ri]), CODE.search(cells[ei])
        if not run or not exp:
            continue  # a record to open (e.g. a CI run), not a command to run
        run, exp = run.group(1), exp.group(1)
        steps.append(dict(src="judges " + cells[ci].split(".")[0], cmd=run, run=run, expect=exp,
                          stated=stated_seconds(cells[ci])))
    return steps


def plan(skip_install=False):
    readme, jmd = read("README.md"), read("docs/writeup.md")
    steps = [] if skip_install else install_steps(readme)
    steps += five_minutes(readme, "Try it in two minutes")
    steps += five_minutes(read("test/README.md"))
    steps += judges(jmd)
    return steps


def limit_for(stated):
    return None if stated is None else max(3 * stated, stated + 30)


def check_expect(expect, out):
    if expect is None:
        return True, ""
    if isinstance(expect, dict):
        n = len(re.findall(r"^[0-9a-f]{4}$", out, re.M))
        return n == expect["hexwords"], f"{n} program words, docs say {expect['hexwords']}"
    if expect in out:
        return True, ""
    # say what the nearest line actually was
    key = expect.split()[0]
    near = [l.strip() for l in out.splitlines() if key in l][-1:] or ["(no line containing it)"]
    return False, f"documented `{expect}` not in output; got `{near[0]}`"


def oss_cad_suite(work):
    """README links the OSS CAD Suite releases page; a judge downloads the latest x64 build."""
    req = urllib.request.Request(
        "https://api.github.com/repos/YosysHQ/oss-cad-suite-build/releases/latest",
        headers={"User-Agent": "readme-literal"})
    tok = os.environ.get("GH_TOKEN")
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    rel = json.load(urllib.request.urlopen(req, timeout=60))
    url = next(a["browser_download_url"] for a in rel["assets"]
               if re.search(r"linux-x64-\d+\.tgz$", a["name"]))
    subprocess.run(f"curl -sSL {shlex.quote(url)} | tar -xz -C {shlex.quote(work)}",
                   shell=True, check=True)
    return os.path.join(work, "oss-cad-suite", "bin"), url


def run(args):
    steps = [s for s in plan(args.skip_install) if s["src"] not in args.skip]
    work = os.path.join(ROOT, "build", "readme-literal")
    os.makedirs(work, exist_ok=True)
    extra_path = []
    # Native-tool installs and the OSS CAD Suite download happen first, as a judge would.
    script = ["set +e", f"cd {shlex.quote(ROOT)}"]
    for i, s in enumerate(steps):
        sp = s.get("special")
        if sp == "oss-cad-suite":
            t = time.time()
            try:
                bindir, url = oss_cad_suite(work)
                extra_path.append(bindir)
                s.update(rc=0, out=url, secs=time.time() - t)
            except Exception as exc:  # noqa: BLE001
                s.update(rc=1, out=str(exc), secs=time.time() - t)
            continue
        if sp == "url":
            t = time.time()
            try:
                code = urllib.request.urlopen(s["cmd"], timeout=30).status
            except Exception as exc:  # noqa: BLE001
                code = str(exc)
            s.update(rc=0 if code == 200 else 1, out=f"HTTP {code}", secs=time.time() - t)
            continue
        if sp == "board":
            missing = [l for l in s["links"] if not os.path.exists(os.path.join(ROOT, l))]
            drv = os.path.join(ROOT, "sw", "ttboard", "chronium.py")
            has = os.path.exists(drv) and re.search(r"^def hello\(", read("sw/ttboard/chronium.py"), re.M)
            s.update(rc=0 if not missing and has else 1, secs=0.0,
                     out=("needs the demo board; not run. " +
                          (f"missing: {missing}. " if missing else "linked files exist. ") +
                          ("chronium.hello defined." if has else "chronium.hello NOT defined.")))
            continue
        if s.get("root"):
            script.append(f"cd {shlex.quote(ROOT)}")
        log = os.path.join(work, f"{i:02d}")
        script.append(f"echo '>>> [{s['src']}] {s['cmd']}'")
        script.append(f"__t=$(date +%s); {{ {s['run']}\n}} > {log}.out 2>&1 < /dev/null; "
                      f"echo $? > {log}.rc; echo $(( $(date +%s) - __t )) > {log}.secs; "
                      f"tail -n 15 {log}.out")
    env = dict(os.environ)
    if extra_path:
        env["PATH"] = os.pathsep.join(extra_path + [env["PATH"]])
    # The installs need a TTY-less 'yes |' only for apt; everything else is verbatim.
    sh = os.path.join(work, "session.sh")
    with open(sh, "w") as f:
        f.write("\n".join(script) + "\n")
    print(f"session script: {sh}\n", flush=True)
    subprocess.run([args.shell, sh], env=env)

    bad = 0
    lines = []
    for i, s in enumerate(steps):
        if "rc" not in s:
            log = os.path.join(work, f"{i:02d}")
            try:
                s["rc"] = int(open(log + ".rc").read())
                s["secs"] = float(open(log + ".secs").read())
                s["out"] = ANSI.sub("", open(log + ".out", errors="replace").read())
            except OSError:
                s.update(rc=-1, secs=0.0, out="did not run")
        ok_out, why = check_expect(s["expect"], s["out"])
        lim = limit_for(s["stated"])
        problems = []
        if s["rc"] != 0:
            tail = [l for l in s["out"].splitlines() if l.strip()][-2:]
            problems.append(f"exit {s['rc']}: " + " | ".join(tail))
        if not ok_out:
            problems.append(why)
        if lim is not None and s["secs"] > lim:
            problems.append(f"took {s['secs']:.0f} s, docs say {s['stated']} s (limit {lim} s)")
        bad += bool(problems)
        lines.append(f"{'FAIL' if problems else 'ok  '}  {s['src']:22} {s['secs']:6.0f} s  "
                     f"{s['cmd']}" + "".join(f"\n        - {p}" for p in problems))
    head = f"README literal, {platform.system()} {platform.machine()}, shell {args.shell}"
    report = "\n".join([head, "=" * len(head)] + lines +
                       ["", f"{bad} of {len(steps)} steps failed."])
    print("\n" + report)
    with open(os.path.join(work, "report.txt"), "w") as f:
        f.write(report + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("```\n" + report + "\n```\n")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["plan", "run"])
    ap.add_argument("--shell", default="bash")
    ap.add_argument("--skip-install", action="store_true")
    ap.add_argument("--skip", action="append", default=[], help="step source to leave out, e.g. 'judges 3'")
    a = ap.parse_args()
    if a.what == "plan":
        for s in plan(a.skip_install):
            print(f"[{s['src']}] {s['cmd']}\n    expect={s['expect']!r} stated={s['stated']} "
                  f"limit={limit_for(s['stated'])}")
        return 0
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
