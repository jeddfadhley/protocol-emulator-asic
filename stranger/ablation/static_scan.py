"""Ablation study, step 1: static use of the five features, no simulation.

For every hand-in of the invented round (60) and the SQUISH round (4):
  - every .pasm file that handin.py names (by file name or by its stem in a
    string) is assembled with the shared assembler and each word is decoded
    by features.word_features; .pasm files handin.py does not name are
    listed apart and not counted;
  - handin.py's own text is searched for the host calls and EngineConfig
    fields that reach a feature's registers.
Writes stranger/ablation/static/usage.json and STATIC.md.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
ROOT = os.path.dirname(STR)
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, HERE)
from pemu.asm import assemble, assemble_file     # noqa: E402
import features as F                             # noqa: E402

HOST_PATTERNS = {
    "R": [r"\bram_write\b", r"\bram_read\b", r"\.dma\(", r"\bdma_wide\b", r"A_RAM_DATA", r"A_DMA\d", r"\bdma_word\b"],
    "C": [r"\bcrc_in\s*=\s*True", r"\bcrc_out\s*=\s*True", r"\bcrc32\s*=\s*True", r"\bcrc_fcs\s*=\s*True",
          r"\bcrc_poly(_x)?\s*=", r"\bcrc_init(_x)?\s*=", r"R_CRC"],
    "L": [r"LINECFG", r"BITINC", r"\bext_writes\b", r"R_LINE", r"linecfg"],
}


def handins():
    out = []
    table = open(os.path.join(STR, "results-invented", "TABLE.md")).read()
    for m in re.finditer(r"^\| (f\d\d[ab]) \| ([^|]+) \| (rx|tx) \| ([^|]+) \| ([^|]+) \|$", table, re.M):
        pid, fam, d, c, g = (x.strip() for x in m.groups())
        for v, grade in (("claude", c), ("gpt", g)):
            out.append({"id": f"{pid}-{v}", "protocol": pid, "family": fam, "direction": d, "vendor": v,
                        "grade": "pass" if grade == "PASS" else grade,
                        "dir": os.path.join(STR, f"{pid}-inv-{v}"), "round": "invented"})
    for pid, d in (("squish-tx", "tx"), ("squish-rx", "rx")):
        for v in ("claude", "gpt"):
            out.append({"id": f"{pid}-{v}", "protocol": pid, "family": "owner-invented", "direction": d,
                        "vendor": v, "grade": "pass",
                        "dir": os.path.join(STR, "inv-squish", "handins", f"{pid}-{v}"), "round": "squish"})
    return out


def scan(h):
    d = h["dir"]
    src = open(os.path.join(d, "handin.py")).read()
    used, unused, progs = {}, [], {}
    other = {}
    words = 0
    for p in sorted(glob.glob(os.path.join(d, "*.pasm"))):
        base = os.path.basename(p)
        stem = base[:-5]
        named = base in src or re.search(r"[\"']" + re.escape(stem) + r"[\"']", src)
        if not named:
            unused.append(base)
            continue
        try:
            prog = assemble_file(p)
        except Exception as e:                       # noqa: BLE001
            progs[base] = {"error": repr(e)[:200]}
            continue
        f, o = F.words_report(prog.code)
        progs[base] = {"words": len(prog.code), "features": {k: len(v) for k, v in f.items()}, "other": o}
        words += len(prog.code)
        for k, v in f.items():
            used.setdefault(k, []).append(f"{base}: {len(v)} word(s)")
        for k, v in o.items():
            other[k] = other.get(k, 0) + v
    host = {}
    for k, pats in HOST_PATTERNS.items():
        hits = sorted({m.group(0) for p in pats for m in re.finditer(p, src)})
        if hits:
            host[k] = hits
            used.setdefault(k, []).append("handin.py: " + ", ".join(hits))
    inline = bool(re.search(r"\bassemble\(", src))
    return {**{k: h[k] for k in ("id", "protocol", "family", "direction", "vendor", "grade", "round")},
            "programs": progs, "unused_pasm": unused, "host": host, "uses": used, "other": other,
            "words": words, "inline_or_generated_program": inline,
            "crc_feed": bool(re.search(r"\bcrc_(in|out)\s*=\s*True", src))}


def main():
    rows = [scan(h) for h in handins()]
    out = os.path.join(HERE, "static")
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, "usage.json"), "w"), indent=1)
    L = ["# Ablation study, step 1: which hand-ins use a \"Beyond PIO\" feature (static)", "",
         "Made by `stranger/ablation/static_scan.py`: assembled programs and the text of `handin.py`,",
         "no simulation. T wait timeouts, C CRC unit, L line decoder, H half-clock edges, R packet RAM + DMA",
         "(the rule is in `stranger/ablation/features.py`). `other` lists what else the programs use that a",
         "stock RP2040 PIO block lacks; those are not disabled in this study.", "",
         "| hand-in | dir | grade | T | C | L | H | R | words | other (not disabled) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        c = lambda k: ("yes" if k in r["uses"] else "-")     # noqa: E731
        L.append(f"| {r['id']} | {r['direction']} | {r['grade']} | {c('T')} | {c('C')} | {c('L')} | {c('H')} | {c('R')} | "
                 f"{r['words']} | {', '.join(sorted(r['other'])) or '-'} |")
    open(os.path.join(out, "STATIC.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))
    for r in rows:
        if r["unused_pasm"] or r["inline_or_generated_program"] or any("error" in p for p in r["programs"].values()):
            print("NOTE", r["id"], "unused:", r["unused_pasm"], "inline:", r["inline_or_generated_program"],
                  [k for k, p in r["programs"].items() if "error" in p])


if __name__ == "__main__":
    main()
