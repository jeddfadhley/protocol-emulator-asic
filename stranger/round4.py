"""Round 4 (ROUND4.md): round3.py's sandbox, audit and copy-back, for round4.txt.

    python3 stranger/round4.py make  <decoder> <dir>          # <dir> must not exist
    python3 stranger/round4.py check <decoder> <dir> <logdir> # audit, after the run
    python3 stranger/round4.py back  <decoder> <dir>          # <dir>/stranger/<decoder>/
                                                              #   -> stranger/<decoder>-r4/

Everything is round3.py's, unchanged, except (all fixed in ROUND4.md before
any round-4 agent ran):

  - the decoders and what is withheld from each (WITHHELD below);
  - `back` copies the attempt to stranger/<decoder>-r4/, because earlier
    rounds' attempts for swim (test 1) and the sweep's five keep
    stranger/<decoder>/;
  - ir_irmp only: the decoder is a ctypes wrapper around the IRMP C library.
    Its sandbox also gets that library's source at the pinned commit
    (decoder/irmp/, read-only) and libirmp.dylib built from it (in the
    sandbox's top folder, where the judge, run from there, finds it), and
    PROMPT.txt gets one more paragraph (IRMP_NOTE), before "Do not read
    anything outside this directory", saying so.
"""
import os
import shutil
import subprocess
import sys
import sysconfig

import round3 as R

SUFFIX = "-r4"

# sw/programs/*.pasm that implement each decoder's protocol (or are built on
# it): withheld from that decoder's agent only. replay_ir plays back any
# captured IR remote (an IR transmitter for every remote protocol); nec_ir
# receives NEC, one of the protocols IRMP detects.
R.WITHHELD = {
    "jitter": [],
    "pjdl": [],
    "st7735": [],
    "cjtag": [],
    "qi": [],
    "swim": [],
    "ir_rc5": ["replay_ir"],
    "ir_irmp": ["replay_ir", "nec_ir"],
}
R.COPIED = R.COPIED + ["stranger/round4.py", "stranger/round4.txt"]

IRMP_NOTE = """
ir_irmp is a wrapper: it passes the samples to the IRMP C library
(libirmp), which detects the IR protocol by itself and reports protocol,
address and command. That library's source, at the decoder's pinned
commit, is in decoder/irmp/; you may read it too. The judge here loads
libirmp.dylib, built from that source, from the current directory, so run
the judge from this directory. The final judging builds the same source.
"""


def lib_dir():
    """libirmp built from the pinned source, once, in build/libirmp/ (not tracked)."""
    return os.path.join(R.ROOT, "build", "libirmp")


def build_libirmp():
    """Compile <pinned>/irmp/irmp-main-sharedlib.c (which includes irmp.c) as
    libirmp.dylib, as libsigrokdecode's Makefile.am builds libirmp.la. Returns
    (path, the command)."""
    from pemu import sigrok
    src = os.path.join(os.path.dirname(sigrok.decoders_dir()), "irmp")
    out = os.path.join(lib_dir(), "libirmp.dylib")
    glib = subprocess.run(["pkg-config", "--cflags", "--libs", "glib-2.0"], capture_output=True,
                          text=True, check=True).stdout.split()
    cmd = (["cc", "-shared", "-O2", "-fPIC", "-undefined", "dynamic_lookup",
            "-I" + sysconfig.get_paths()["include"]] + glib
           + ["-o", out, os.path.join(src, "irmp-main-sharedlib.c")])
    if not os.path.exists(out):
        os.makedirs(lib_dir(), exist_ok=True)
        subprocess.run(cmd, check=True)
    return out, " ".join(cmd)


def make(proto, dest, dirty=False):
    R.make(proto, dest, dirty)
    if proto != "ir_irmp":
        return
    from pemu import sigrok
    dest = os.path.abspath(dest)
    src = os.path.join(os.path.dirname(sigrok.decoders_dir()), "irmp")
    shutil.copytree(src, os.path.join(dest, "decoder", "irmp"), ignore=R.IGNORE)
    lib, cmd = build_libirmp()
    shutil.copy2(lib, os.path.join(dest, "libirmp.dylib"))
    for dirpath, _, files in os.walk(os.path.join(dest, "decoder", "irmp")):
        for name in files:
            os.chmod(os.path.join(dirpath, name), 0o444)
    os.chmod(os.path.join(dest, "libirmp.dylib"), 0o555)
    with open(os.path.join(dest, "PROMPT.txt")) as f:
        prompt = f.read()
    mark = "Do not read anything outside this directory"
    assert prompt.count(mark) == 1
    with open(os.path.join(dest, "PROMPT.txt"), "w") as f:
        f.write(prompt.replace(mark, IRMP_NOTE.lstrip("\n") + mark))
    with open(os.path.join(dest, "SOURCE.txt"), "a") as f:
        f.write(f"libirmp.dylib: {cmd}\n")
    print(f"  ir_irmp: decoder/irmp/ and libirmp.dylib added")


_sources = R.sources


def sources(proto):
    out = _sources(proto)
    if proto == "ir_irmp":
        from pemu import sigrok
        src = os.path.join(os.path.dirname(sigrok.decoders_dir()), "irmp")
        for name in os.listdir(src):
            if not name.startswith("."):
                out[f"decoder/irmp/{name}"] = os.path.join(src, name)
        out["libirmp.dylib"] = os.path.join(lib_dir(), "libirmp.dylib")
    return out


R.sources = sources          # round3.check() audits against these


def back(proto, dest):
    src = os.path.join(dest, "stranger", proto)
    if not os.path.isfile(os.path.join(src, "attempt.py")):
        print(f"warning: {src} has no attempt.py", file=sys.stderr)
    out = os.path.join(R.HERE, proto + SUFFIX)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting an attempt")
    shutil.copytree(src, out, ignore=R.IGNORE)
    print(f"copied {src} -> {out}")


if __name__ == "__main__":
    args = sys.argv[1:]
    dirty = "--dirty" in args
    args = [a for a in args if a != "--dirty"]
    if not args or args[0] not in ("make", "back", "check") or \
            len(args) != (4 if args[0] == "check" else 3):
        sys.exit(__doc__)
    if args[1] not in R.WITHHELD:
        sys.exit(f"{args[1]} is not a round-4 decoder (round4.txt)")
    if args[0] == "make":
        make(args[1], args[2], dirty)
    elif args[0] == "back":
        back(args[1], args[2])
    else:
        R.check(args[1], args[2], args[3])
