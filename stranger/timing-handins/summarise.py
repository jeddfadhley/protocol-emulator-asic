import glob, hashlib, json, os, re, sys
from collections import Counter, defaultdict

repo, inp = sys.argv[1:3]
data = json.load(open(inp))
S = os.path.join(repo, "stranger")


def direction(h):
    r, n = h["round"], h["name"]
    if r in ("R1", "R4", "R5"):
        return "tx"
    if r in ("XV", "RX"):
        return "rx"
    if r == "SQ":
        return "rx" if "-rx-" in n else "tx"
    m = re.search(r'DIRECTION = "(\w+)"', open(os.path.join(S, n, "attempt.py")).read())
    return m.group(1)


def fifo_part(t):
    keep = [p.strip() for p in t.split(",") if re.match(r"\s*(autopull|autopush|PULL_THRESH|PUSH_THRESH|CRC_IN|CRC_OUT|CRC_FCS)", p)]
    return ", ".join(keep)


cert = {}
for f in glob.glob(os.path.join(repo, "docs", "certify-results", "*.json")):
    try:
        d = json.load(open(f))
    except Exception:
        continue
    if isinstance(d, dict) and "code_sha256" in d:
        cert.setdefault(d["code_sha256"], []).append(d)


def reason(e, f):
    w, src = f["why"], f["src"].split()[0] if f.get("src") else ""
    if "writes with data" in w:
        return "waits on a pin it also drives with data (shared or bidirectional line)"
    if "input pin" in w or w.startswith("pin") or "JMP_PIN" in w:
        return f"{src} on an input pin (reads the line and reacts)"
    if src in ("jmp", "skip", "wake"):
        return f"{src} on a data value ({w})"
    if src in ("mov", "out") and "pc" in f["src"]:
        return "computed jump from data (mov/out pc)"
    return f"{src}: {w}"[:80]


def coarse(r):
    if r.startswith("waits on a pin"):
        return "wait on own data-driven pin"
    if "input pin" in r:
        return "branch/skip on input pin"
    if r.startswith("jmp on a data") or r.startswith("skip on a data") or r.startswith("wake on a data"):
        return "jmp/skip on data (FIFO word, count or length)"
    if r.startswith("computed jump"):
        return "computed jump from data"
    if r.startswith("analysis"):
        return "analysis incomplete"
    return "other: " + r


rows = []
for h in data:
    d = direction(h)
    engs = h.get("engines", [])
    if not engs:
        rows.append(dict(h=h, dir=d, cls="no capture", reasons=[]))
        continue
    writes = any(e.get("writes_pins") for e in engs)
    reasons, coarse_r = [], set()
    for e in engs:
        if not e.get("flagged"):
            continue
        if e.get("error"):
            reasons.append("tool error"); coarse_r.add("tool error")
        if e.get("complete") is False:
            reasons.append("analysis incomplete (state limit)"); coarse_r.add("analysis incomplete")
        for f in e.get("flags", []):
            if f.get("pc") is None:
                reasons.append(f["why"]); coarse_r.add(f["why"]); continue
            r = reason(e, f)
            reasons.append(f"E{e['engine']} line {f['line']} `{f['src'].strip()}`: {r}")
            coarse_r.add(coarse(r))
    flagged_any = any(e.get("flagged") for e in engs)
    flagged_writer = any(e.get("flagged") for e in engs if e.get("writes_pins"))
    if not writes:
        cls = "no output pins"
    elif not flagged_any:
        cls = "qualifies"
    elif not flagged_writer:
        cls = "pin engines pass, helper engine flagged"
    else:
        cls = "flagged"
    nomap = None
    if cls == "qualifies":
        nomap = not any(e.get("flagged_nomap") for e in engs)
    obl_ok = all(e.get("obl_n", 1) == 0 for e in engs if e.get("writes_pins") or True)
    # certificates from the 16 Dec counted run
    certs = []
    for e in engs:
        if not e.get("writes_pins"):
            continue
        sha = hashlib.sha256(" ".join(f"{w:04x}" for w in e["code"]).encode()).hexdigest()
        for c in cert.get(sha, []):
            certs.append((e["engine"], c["program"], c.get("verdict"), c.get("certified"), c.get("tool_cfg"),
                          fifo_part(c.get("tool_cfg", "")) == fifo_part(e["cfg"])))
    rows.append(dict(h=h, dir=d, cls=cls, reasons=reasons, coarse=sorted(coarse_r), nomap=nomap,
                     obl_ok=obl_ok, certs=certs, words=[e["words"] for e in engs],
                     cfgs=[f"E{e['engine']}: {e['cfg']}" for e in engs]))

json.dump([dict(round=r["h"]["round"], name=r["h"]["name"], dir=r["dir"], cls=r["cls"], capture=r["h"]["capture"],
                coarse=r.get("coarse"), reasons=r["reasons"][:6], nomap=r.get("nomap"), obl_ok=r.get("obl_ok"),
                certs=r.get("certs"), cfgs=r.get("cfgs")) for r in rows],
          open(inp.replace(".json", "-rows.json"), "w"), indent=1)

order = ["R1", "R4", "R5", "RX", "XV", "INV", "SQ"]
for rnd in order:
    for d in ("tx", "rx"):
        rs = [r for r in rows if r["h"]["round"] == rnd and r["dir"] == d]
        if not rs:
            continue
        c = Counter(r["cls"] for r in rs)
        cr = Counter(x for r in rs if r["cls"] != "qualifies" for x in r.get("coarse", []))
        print(f"{rnd} {d} n={len(rs)} " + ", ".join(f"{k}: {v}" for k, v in c.most_common()))
        print("   reasons:", dict(cr.most_common()))
        q = [r for r in rs if r["cls"] == "qualifies"]
        print("   qualify:", [(r["h"]["name"], "nomap-ok" if r["nomap"] else "nomap-FLAG", "obl" if r["obl_ok"] else "obl-DIFF",
                               [(c[2], c[3], c[5]) for c in r["certs"]]) for r in q])
bad = [(r["h"]["round"], r["h"]["name"], r["h"]["capture"], r["h"].get("err")) for r in rows if r["cls"] == "no capture" or r["h"]["capture"] == "error"]
print("capture problems:", bad)
