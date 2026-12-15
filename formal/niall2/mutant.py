"""Second negative control: are the added helper invariants really checked?
control.py's FAIL comes from the claim-only search, which drops every helper, so it
does not exercise them. Here one added helper at a time is made false and the
follow-up harness is run through the same steps as prove.py (base case and
induction step at k = 6). The false helper's own assertion must fail in one of
the two; a mutant that passes both voids the follow-up.

    cd formal && python3 niall2/mutant.py --out OUT
Exit status 0 only when every mutant is caught. A check of the method, not a verdict."""
import argparse, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FORMAL, "niall"))
sys.path.insert(0, HERE)
import inv                                                      # noqa: E402
import prove                                                    # noqa: E402

K = 6


def _flip(cond):          # the expected register value with its low bit flipped
    return re.sub(r"(\d+)'h([0-9a-f]+)", lambda m: "%s'h%x" % (m.group(1), int(m.group(2), 16) ^ 1), cond)


# kind: (job, helper, what the false version says, new (cond, guard) from the old)
MUTANTS = {
    "pc":    ("pdm_mic", "h_n2_e0_pc_reach", "one reachable PC left out of the set",
              lambda c, g: (" || ".join(c.split(" || ")[:-1]), g)),
    "pop":   ("spi_master", "h_n2_e0_pop_armed", "the RX read-snapshot flag is never set",
              lambda c, g: ("!a_e0_pop_armed && !b_e0_pop_armed", g)),
    "idle":  ("pdm_mic", "h_n2_idle", "no engine is enabled one clock after the start write either",
              lambda c, g: (c, "cyc <= SCR_N + 7'd1")),
    "cfg":   ("pdm_mic", "h_n2_e0_cfg_clkdiv", "CLKDIV holds a value the script did not write",
              lambda c, g: (_flip(c), g)),
    "annul": ("spi_master", "h_n2_e0_annul_pc", "the cancel flag is never set, in a program with a skip",
              lambda c, g: ("1'b0", g)),
}
_orig = inv.invariants
_cur = None


def _invariants(job, meta):
    decl, out = _orig(job, meta)
    _, helper, _, f = MUTANTS[_cur]
    new = [(n, *(f(c, g) if n == helper else (c, g))) for n, c, g in out]
    assert sum(1 for n, _, _ in out if n == helper) == 1 and new != out, helper
    return decl, new


def main():
    global _cur
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inv.invariants = _invariants
    ok = True
    for _cur, (job, helper, says, _) in MUTANTS.items():
        r = prove.Runner2(job, os.path.join(os.path.abspath(a.out), "mutant_" + _cur), 20)
        path, meta = r.harness("m", [])
        smt = r.smt2("m", path, half=True)
        res = []
        for mode in ("bmc", "ind"):
            st = r.smtbmc(f"m.{mode}", smt, K, mode, 600)
            failed = [meta["assert_lines"].get(n) for n in st["failed_lines"]]
            res.append((mode, st["status"], failed))
        os.remove(smt)
        caught = any(s == "FAILED" and helper in f for _, s, f in res)
        ok &= caught
        print(f"mutant {_cur} ({job}, {helper}: {says}): "
              + "; ".join(f"{'base case' if m == 'bmc' else 'induction step'} {s} {f if f else ''}".strip() for m, s, f in res)
              + (" -> caught" if caught else " -> NOT CAUGHT"), flush=True)
    print("mutants:", "all caught, as they must be" if ok else "NOT all caught")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
