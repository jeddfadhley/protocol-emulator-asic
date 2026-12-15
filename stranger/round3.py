"""Round 3 (ROUND3.md): build each agent's sandbox, audit it, bring the attempt home.

    python3 stranger/round3.py make  <decoder> <dir>          # <dir> must not exist
    python3 stranger/round3.py check <decoder> <dir> <logdir> # audit, after the run
    python3 stranger/round3.py back  <decoder> <dir>          # <dir>/stranger/<decoder>/
                                                              #   -> stranger/<decoder>/

The sandbox is sandbox.py's (stranger tests 1, 2 and the sweep) with these
differences, all fixed in ROUND3.md before any round-3 agent ran:

  - sw/pemu/ holds only the modules the judge and the example import
    (PEMU_KEEP); the rest of sw/pemu/ carries PEMU's own setups and expected
    decoder output for the shipped protocols, so it is withheld from every
    round-3 agent.
  - sw/programs/ is complete except the programs that implement the agent's
    own protocol (WITHHELD).
  - The uart agent's example attempt is stranger/example_spi/ (example_uart
    is the UART answer); every other agent gets stranger/example_uart/.
  - The judge's decoder files are the agent's own copy, build/libsigrokdecode/
    inside the sandbox: decoders/<decoder>/ and decoders/common/ (the same
    files as decoder/) and the example's decoder (uart, or spi for the uart
    agent), with a git stub whose HEAD names the pinned commit
    (sigrok.decoders_dir() checks it). No checkout is shared between agents.
  - <dir>/.tmp is the agent's private scratch folder (Python's tempfile uses
    it); the shell's $TMPDIR, which Claude Code sets to its per-user folder
    shared by every session, is write-only (no reads in /private/tmp).
  - <dir>/.harness/sitecustomize.py (on PYTHONPATH) logs, for every Python
    process the agent starts, each file opened or directory listed outside
    the sandbox and the Python installation, and every subprocess, to
    <dir>/.access/<pid>.log.
"""
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sw"))

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")

# The judge's import closure (stranger/judge.py plus the example attempts):
# measured on 2026-12-09 with sys.modules after judging example_uart.
PEMU_KEEP = ["__init__.py", "asm.py", "bench.py", "host.py", "hostapi.py", "model.py",
             "periph.py", "sigrok.py", "sigrok_cli.py"]

# sw/programs/*.pasm that implement each decoder's protocol (or are built on
# it): withheld from that decoder's agent only.
WITHHELD = {
    "am230x": ["dht22"],
    "can": ["can_tx", "can_rx", "can_rx_line"],
    "dali": ["dali"],
    "graycode": ["quadrature"],
    "i2c": ["i2c_master", "smbus_pec"],
    "i2s": ["i2s"],
    "ir_nec": ["nec_ir", "replay_ir"],
    "jtag": ["jtag"],
    "mdio": ["mdio"],
    "onewire_link": ["onewire"],
    "ps2": ["ps2_host"],
    "rgb_led_ws281x": ["ws2812"],
    "sdcard_sd": ["sd_cmd"],
    "spi": ["spi_master", "spi_fast", "spi_device", "qspi_read", "sd_cmd"],
    "swd": ["swd"],
    "uart": ["uart_tx", "uart_tx_min", "uart_rx", "lin", "irda_tx", "irda_tx_min"],
    "usb_signalling": ["usb_ls_tx", "usb_ls_rx", "usb_fs_rx"],
    "wiegand": ["wiegand"],
    "z80": [],
}

COPIED = ["docs/isa.md", "docs/programming.md", "sw/programs", "sw/pemu", "stranger/judge.py",
          "stranger/example_uart", "stranger/example_spi", "stranger/prompt-round3.txt",
          "stranger/round3.py", "stranger/round3.txt"]

SITECUSTOMIZE = r'''"""Round 3 access log (ROUND3.md). Not part of the chip or the judge."""
import os as _os
import sys as _sys
import time as _time

_ROOT = _os.environ.get("R3_ROOT")
if _ROOT:
    _real = _os.path.realpath
    import site as _site
    _OK = tuple({_real(_ROOT), _real(_sys.base_prefix), _real(_sys.prefix),
                 _real(_site.getusersitepackages())}) + (
        "/dev", "/System", "/usr/lib", "/usr/share", "/private/var/db/timezone",
        "/private/var/db/dyld", "/Library/Preferences/Logging")
    _LOG = _os.path.join(_ROOT, ".access", f"{_os.getpid()}.log")
    _busy = []

    def _write(line):
        _busy.append(1)
        try:
            _os.makedirs(_os.path.dirname(_LOG), exist_ok=True)
            with open(_LOG, "a") as f:
                f.write(f"{_time.time():.3f} {line}\n")
        except Exception:
            pass
        finally:
            _busy.pop()

    def _outside(p):
        try:
            if isinstance(p, int):
                return None
            if isinstance(p, bytes):
                p = p.decode(errors="replace")
            p = _real(_os.path.join(_os.getcwd(), _os.fspath(p)))
        except Exception:
            return None
        return None if p.startswith(_OK) else p

    def _hook(ev, args):
        if _busy:
            return
        if ev in ("open", "os.listdir", "os.scandir", "glob.glob", "os.chdir"):
            p = _outside(args[0] if args else ".")
            if p:
                _write(f"{ev} {p}")
        elif ev in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn"):
            _write(f"{ev} {args!r}"[:2000])

    # Python's temp files go to the agent's own .tmp (the shell's $TMPDIR,
    # Claude Code's shared /tmp/claude-<uid>, is write-only in the sandbox)
    try:
        import tempfile as _tempfile
        _tempfile.tempdir = _os.path.join(_ROOT, ".tmp")
        _os.environ["TMPDIR"] = _tempfile.tempdir
    except Exception:
        pass
    _write(f"start {_sys.argv!r}"[:2000])
    _sys.addaudithook(_hook)
'''


EXAMPLE_DECODER = {"example_uart": "uart", "example_spi": "spi"}


def example_for(proto):
    return "example_spi" if proto == "uart" else "example_uart"


def _git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True,
                          check=True).stdout


def make(proto, dest, dirty=False):
    if proto not in WITHHELD:
        sys.exit(f"{proto} is not a round-3 decoder")
    st = _git("status", "--porcelain", "--", *COPIED)
    if st.strip() and not dirty:
        sys.exit("uncommitted changes in what the sandbox copies:\n" + st)
    head = _git("rev-parse", "HEAD").strip()
    from pemu import sigrok
    decoders = sigrok.decoders_dir()
    if not os.path.isdir(os.path.join(decoders, proto)):
        sys.exit(f"no sigrok decoder named {proto!r} at the pinned commit")
    if os.path.exists(dest):
        sys.exit(f"{dest} exists; give a new directory")
    dest = os.path.abspath(dest)
    if dest.startswith(ROOT + os.sep):
        sys.exit("the sandbox must be outside the repository")
    os.makedirs(os.path.join(dest, "docs"))
    for f in ("isa.md", "programming.md"):
        shutil.copy2(os.path.join(ROOT, "docs", f), os.path.join(dest, "docs", f))
    withheld = {w + ".pasm" for w in WITHHELD[proto]}
    shutil.copytree(os.path.join(ROOT, "sw", "programs"), os.path.join(dest, "sw", "programs"),
                    ignore=lambda d, names: set(IGNORE(d, names)) | (withheld & set(names)))
    os.makedirs(os.path.join(dest, "sw", "pemu"))
    for f in PEMU_KEEP:
        shutil.copy2(os.path.join(ROOT, "sw", "pemu", f), os.path.join(dest, "sw", "pemu", f))
    ex = example_for(proto)
    os.makedirs(os.path.join(dest, "stranger", ex))
    shutil.copy2(os.path.join(HERE, "judge.py"), os.path.join(dest, "stranger", "judge.py"))
    shutil.copy2(os.path.join(HERE, ex, "attempt.py"),
                 os.path.join(dest, "stranger", ex, "attempt.py"))
    os.makedirs(os.path.join(dest, "stranger", proto))
    pinned = os.path.join(dest, "build", "libsigrokdecode")
    for d in (proto, "common"):
        shutil.copytree(os.path.join(decoders, d), os.path.join(dest, "decoder", d), ignore=IGNORE)
    for d in (proto, "common", EXAMPLE_DECODER[ex]):
        shutil.copytree(os.path.join(decoders, d), os.path.join(pinned, "decoders", d),
                        ignore=IGNORE, dirs_exist_ok=True)
    for d in ("objects", "refs"):
        os.makedirs(os.path.join(pinned, ".git", d))
    with open(os.path.join(pinned, ".git", "HEAD"), "w") as f:
        f.write(sigrok.COMMIT + "\n")
    os.makedirs(os.path.join(dest, ".tmp"))
    os.makedirs(os.path.join(dest, ".access"))
    os.makedirs(os.path.join(dest, ".harness"))
    with open(os.path.join(dest, ".harness", "sitecustomize.py"), "w") as f:
        f.write(SITECUSTOMIZE)
    with open(os.path.join(HERE, "prompt-round3.txt")) as f:
        prompt = (f.read().replace("{proto}", proto).replace("{decoder}", proto)
                  .replace("{example}", ex))
    with open(os.path.join(dest, "PROMPT.txt"), "w") as f:
        f.write(prompt)
    for top in ("docs", "sw", "decoder", "build", ".harness", os.path.join("stranger", "judge.py"),
                os.path.join("stranger", ex)):
        p = os.path.join(dest, top)
        for dirpath, _, files in os.walk(p) if os.path.isdir(p) else [(None, None, [p])]:
            for name in files:
                fp = name if dirpath is None else os.path.join(dirpath, name)
                os.chmod(fp, 0o444)
    with open(os.path.join(dest, "SOURCE.txt"), "w") as f:
        f.write(f"commit {head}{' + uncommitted changes (dry run)' if st.strip() else ''}\n"
                f"decoders {sigrok.COMMIT}\n")
    print(f"sandbox for {proto}: {dest} (from {head[:12]}{', DIRTY' if st.strip() else ''}); "
          f"withheld: {', '.join(sorted(withheld)) or 'nothing'}; example {ex}")


def back(proto, dest):
    src = os.path.join(dest, "stranger", proto)
    if not os.path.isfile(os.path.join(src, "attempt.py")):
        print(f"warning: {src} has no attempt.py", file=sys.stderr)
    out = os.path.join(HERE, proto)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting an attempt")
    shutil.copytree(src, out, ignore=IGNORE)
    print(f"copied {src} -> {out}")


def sources(proto):
    """sandbox path -> the file it was copied from."""
    from pemu import sigrok
    dec = sigrok.decoders_dir()
    out = {}
    for f in ("isa.md", "programming.md"):
        out[f"docs/{f}"] = os.path.join(ROOT, "docs", f)
    withheld = {w + ".pasm" for w in WITHHELD[proto]}
    prog = os.path.join(ROOT, "sw", "programs")
    for name in os.listdir(prog):
        if name not in withheld and not name.startswith(".") and name != "__pycache__":
            out[f"sw/programs/{name}"] = os.path.join(prog, name)
    for f in PEMU_KEEP:
        out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
    ex = example_for(proto)
    for d in (proto, "common", EXAMPLE_DECODER[ex]):
        for dirpath, dirs, files in os.walk(os.path.join(dec, d)):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for name in files:
                if name.endswith(".pyc") or name == ".DS_Store":
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, dec)
                if d != EXAMPLE_DECODER[ex] or d == proto:
                    out[f"decoder/{rel}"] = full
                out[f"build/libsigrokdecode/decoders/{rel}"] = full
    ex = example_for(proto)
    out["stranger/judge.py"] = os.path.join(HERE, "judge.py")
    out[f"stranger/{ex}/attempt.py"] = os.path.join(HERE, ex, "attempt.py")
    return out


# Text in a tool call that reaches outside the sandbox or the network.
FLAG = re.compile(r"https?://|\bcurl\b|\bwget\b|\bgit\b|\bpip\b|\.\./|~|\$HOME|"
                  r"(?<![\w.<])/(?:Users|home|private|tmp|var|opt|etc|Volumes|Library)\b")
# Text in a tool result that shows something outside the sandbox.
SEEN = re.compile(r"(?<![\w.<])/(?:Users|home|private|tmp|var|Volumes)/[^\s'\"),:]*")


def check(proto, dest, logdir):
    """Audit: files changed/added/removed in the sandbox tree, the agent's
    private temp dir, the Python access log, and every tool call or result
    in the transcript that reaches or shows anything outside the sandbox.
    Everything flagged is for a person to review (ROUND3.md, breaches)."""
    dest = os.path.abspath(dest)
    src = sources(proto)
    own = f"stranger/{proto}/"
    ours = {"PROMPT.txt", "SOURCE.txt", ".harness/sitecustomize.py",
            "build/libsigrokdecode/.git/HEAD"}
    seen, changed, added, tmp, access = set(), [], [], [], []
    for dirpath, dirs, files in os.walk(dest):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            rel = os.path.relpath(os.path.join(dirpath, name), dest).replace(os.sep, "/")
            if rel.startswith(".tmp/"):
                tmp.append(rel)
                continue
            if rel.startswith(".access/"):
                access.append(rel)
                continue
            if rel.startswith(own) or rel in ours or name.endswith(".pyc") or name == ".DS_Store":
                continue
            if rel in src:
                seen.add(rel)
                if not filecmp.cmp(os.path.join(dest, rel), src[rel], shallow=False):
                    changed.append(rel)
            else:
                added.append(rel)
    missing = sorted(set(src) - seen)
    print(f"{proto}: {len(changed)} read-only files changed, {len(missing)} removed, "
          f"{len(added)} files added outside {own}; {len(tmp)} files in its $TMPDIR")
    for kind, lst in (("changed", changed), ("removed", missing), ("added", added),
                      ("tmp", tmp)):
        for rel in lst:
            print(f"  {kind}: {rel}")
    roots = sorted({dest, os.path.realpath(dest)}, key=len, reverse=True)

    def strip(text):
        for r in roots:
            text = text.replace(r, "<sandbox>")
        return text

    lines = []
    for rel in sorted(access):
        with open(os.path.join(dest, rel)) as f:
            for ln in f:
                if ln.split(" ", 2)[1:2] == ["start"]:
                    continue
                lines.append(f"{rel}: {strip(ln.rstrip())}")
    print(f"  python access log: {len(access)} processes, {len(lines)} entries outside "
          "the sandbox and Python:")
    for ln in lines:
        print("   ", ln[:400])
    tpath = os.path.join(logdir, "transcript.jsonl")
    if not os.path.exists(tpath):
        print("  no transcript.jsonl to audit")
        return
    calls, flagged, shown, denied = 0, [], [], []
    with open(tpath) as f:
        for line in f:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            content = (ev.get("message") or {}).get("content")
            if not isinstance(content, list):
                continue
            for c in content:
                if not isinstance(c, dict):
                    continue
                if ev.get("type") == "assistant" and c.get("type") == "tool_use":
                    calls += 1
                    text = strip(json.dumps(c.get("input", {})))
                    if c.get("name") not in ("Read", "Write", "Edit", "Glob", "Grep", "Bash") \
                            or FLAG.search(text):
                        flagged.append(f"{c.get('id', '')[-8:]} {c.get('name')}: {text[:300]}")
                elif c.get("type") == "tool_result":
                    body = c.get("content")
                    body = body if isinstance(body, str) else json.dumps(body)
                    body = strip(body)
                    hits = sorted(set(SEEN.findall(body)))
                    if hits:
                        shown.append(f"{c.get('tool_use_id', '')[-8:]}: {' '.join(hits)[:400]}")
                    if re.search(r"Operation not permitted|sandbox|deny\(", body, re.I):
                        denied.append(f"{c.get('tool_use_id', '')[-8:]}: "
                                      + re.sub(r"\s+", " ", body)[:300])
    print(f"  transcript: {calls} tool calls, {len(flagged)} to review "
          "(outside paths, network, git, other tools):")
    for fl in flagged:
        print("   ", fl)
    print(f"  tool results showing paths outside the sandbox: {len(shown)}")
    for s in shown:
        print("   ", s)
    print(f"  tool results mentioning a denial or the sandbox: {len(denied)}")
    for s in denied:
        print("   ", s)


if __name__ == "__main__":
    args = sys.argv[1:]
    dirty = "--dirty" in args
    args = [a for a in args if a != "--dirty"]
    if not args or args[0] not in ("make", "back", "check") or \
            len(args) != (4 if args[0] == "check" else 3):
        sys.exit(__doc__)
    if args[0] == "make":
        make(args[1], args[2], dirty)
    elif args[0] == "back":
        back(args[1], args[2])
    else:
        check(args[1], args[2], args[3])
