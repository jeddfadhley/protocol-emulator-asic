"""Build the follow-up netlists build/n2/tt_x.v and build/n2/tt_xh.v: formal/ni_pad.sh's
own recipe, unchanged, with extra signals lifted to output ports (extra.py), and
build/n2/ni_pad_chip2.vh, formal/ni_pad_chip.vh with those ports connected.

    cd formal && python3 niall2/build.py

ni_pad.sh is not edited: its text is read, the two signal lists are extended and
`build/` becomes `build/n2/`; every substitution is counted so a changed ni_pad.sh
stops this script instead of building something else."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from extra import ENGINE, CORE


def sub(text, old, new, count=None):
    n = text.count(old)
    assert n >= 1 and (count is None or n == count), (old, n)
    return text.replace(old, new)


def main():
    sh = open(os.path.join(FORMAL, "ni_pad.sh")).read()
    sh = sub(sh, 'cop_ready pin_in"', "cop_ready pin_in " + " ".join(n for n, _ in ENGINE) + '"', 1)
    sh = sub(sh, 'dma0 dma1 imem_sel bank freeze"', "dma0 dma1 imem_sel bank freeze " + " ".join(n for n, _ in CORE) + '"', 1)
    sh = sub(sh, "build/", "build/n2/")
    sh = sub(sh, "mkdir -p build\n", "mkdir -p build/n2\n", 1)
    sh = sub(sh, "-Ibuild ", "-Ibuild/n2 ")
    tmp = os.path.join(FORMAL, ".ni_pad_build2.sh")
    open(tmp, "w").write(sh)
    try:
        subprocess.run(["sh", tmp], cwd=FORMAL, check=True, env=dict(os.environ, NI_PAD_ONLY="none"))
    finally:
        os.remove(tmp)
    vh = open(os.path.join(FORMAL, "ni_pad_chip.vh")).read()
    wires, ports = [], []
    for e in range(3):
        for n, w in ENGINE:
            wires.append(f"wire [{w-1}:0] C``_e{e}_{n};")
            ports.append(f".e{e}_{n}(C``_e{e}_{n})")
    for n, w in CORE:
        wires.append(f"wire [{w-1}:0] C``_{n};")
        ports.append(f".c_{n}(C``_{n})")
    vh = sub(vh, "  `NI_TT chip_``C ( \\\n", "  " + " ".join(wires) + " \\\n  `NI_TT chip_``C ( \\\n", 1)
    vh = sub(vh, ".c_freeze(C``_freeze)); \\\n", ".c_freeze(C``_freeze), " + ", ".join(ports) + "); \\\n", 1)
    open(os.path.join(FORMAL, "build", "n2", "ni_pad_chip2.vh"), "w").write(vh)
    # the extra ports are the only difference from build/tt_x.v when that exists
    print("build/n2/tt_x.v, build/n2/tt_xh.v, build/n2/ni_pad_chip2.vh written;",
          len(ports), "extra ports")


if __name__ == "__main__":
    main()
