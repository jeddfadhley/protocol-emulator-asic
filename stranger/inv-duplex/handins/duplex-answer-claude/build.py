"""X.src -> X.pasm: replaces each ALIGN line by the nops that take the program
to the next 64-word page. (Development aid; the hand-in loads the .pasm.)"""
import os
import re
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(H, "..", "..", "sw"))
from pemu import assemble  # noqa: E402

for name in ("answer", "watch"):
    out, n, pad = [], 0, 0
    for line in open(os.path.join(H, name + ".src")):
        t = line.split(";")[0].strip()
        if t == "ALIGN":
            k = -n % 64
            out += ["    nop                     ; fill to the next page\n"] * k
            print(name, "page", (n - 1) // 64, "used", (n - 1) % 64 + 1)
            n += k
            pad += k
            continue
        out.append(line)
        t = re.sub(r"^\w+:\s*", "", t)
        if t and not t.startswith("."):
            n += 2 if t.startswith("ljmp") else 1
    src = "".join(out)
    p = assemble(src)
    assert len(p) == n
    open(os.path.join(H, name + ".pasm"), "w").write(src)
    print(name, len(p), "words,", pad, "of them filler nops,", n - pad, "instructions")
