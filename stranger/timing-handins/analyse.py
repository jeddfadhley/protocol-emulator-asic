"""Classify every captured hand-in with the timing pass (pemu.timing) and the
independent syntactic check (pemu.oblivious). usage: analyse.py REPO CAPDIR OUT.json"""
import glob, json, os, pickle, sys
from collections import Counter

repo, capdir, outp = sys.argv[1:4]
sys.path.insert(0, os.path.join(repo, "sw"))
from pemu import timing as T, oblivious as O  # noqa


def tcfg(c, pinmap=True):
    kw = dict(autopull=c.autopull, autopush=c.autopush, pull_thresh=c.pull_thresh & 15,
              push_thresh=c.push_thresh & 15, crc_in=c.crc_in, crc_out=c.crc_out, crc_fcs=c.crc_fcs,
              x=c.x & 0xFFFF, y=c.y & 0xFFFF, crc=c.crc_init & 0xFFFF)
    if pinmap:
        kw.update(in_base=c.in_base & 15, out_base=c.out_base & 15, out_count=c.out_count & 15,
                  jmp_pin=c.jmp_pin & 15, diff=bool(c.diff))
    return T.Cfg(**kw)


out = []
for p in sorted(glob.glob(os.path.join(capdir, "*.pkl"))):
    rnd, name = os.path.basename(p)[:-4].split("__", 1)
    try:
        rec = pickle.load(open(p, "rb"))
    except Exception as e:
        out.append(dict(round=rnd, name=name, capture="unreadable " + repr(e)))
        continue
    # (engine, program) -> configs seen
    progs = {}
    for e, prog, o in rec["loads"]:
        progs.setdefault((repr(e), tuple(prog.code)), [prog, []])
    for e, prog, o, c in rec["cfgs"]:
        progs.setdefault((repr(e), tuple(prog.code)), [prog, []])[1].append(c)
    engines = []
    for (e, code), (prog, cfgs) in progs.items():
        if not cfgs:
            cfgs = [None]
        # X/Y/CRC: constant only if every configuration of this program sets the same value
        seen = set()
        for c in cfgs:
            if c is None:
                tc_list = [(T.Cfg(), T.Cfg())]
            else:
                tc_list = [(tcfg(c), tcfg(c, pinmap=False))]
            for tc, tc_nomap in tc_list:
                key = tc.text()
                if key in seen:
                    continue
                seen.add(key)
                ent = dict(engine=e, words=len(prog.code), cfg=key, crc32=bool(c and c.crc32))
                try:
                    res = T.analyse(prog, tc)
                    ent.update(writes_pins=res.writes_pins, complete=res.complete, flagged=res.flagged,
                               flags=[dict(pc=f["pc"], why=f["why"], line=f["line"], src=f["src"]) for f in res.flags][:12], nflags=len(res.flags),
                               waits=len(res.waits))
                    r2 = T.analyse(prog, tc_nomap)
                    ent["flagged_nomap"] = r2.flagged
                except Exception as ex:
                    ent.update(error="analyse: " + repr(ex)[:200], flagged=True, writes_pins=None)
                try:
                    dd = O.data_decisions(prog, tc)
                    ent["obl"] = [str(t) for _, t in dd][:8]
                    ent["obl_n"] = len(dd)
                except Exception as ex:
                    ent["obl_err"] = repr(ex)[:200]
                if c is not None and c.crc32:
                    ent["flagged"] = True
                    ent.setdefault("flags", []).append(dict(pc=None, why="CRC32 not modelled by the tool"))
                ent["code"] = list(prog.code)
                ent["lines"] = prog.lines
                engines.append(ent)
    out.append(dict(round=rnd, name=name, capture=rec["status"], err=rec["err"], engines=engines))

json.dump(out, open(outp, "w"), indent=1, default=str)
print(len(out), "hand-ins")
