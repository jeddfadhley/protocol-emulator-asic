"""The playground's "Verify with the real model": the Python side, run in the browser by Pyodide.

The page (template.html) runs a JavaScript port of the model (pemu.js). When asked, it re-runs the same
session with recording on (play.js Session, opts.record) and sends this module what that run did: the
programs' sources, what pemu.js assembled from them, and every clock's stimulus, which is the host bus
operation (write, read, pre-read, read commit, address, data) and the ui_in pins. The stimulus is this page's
own run, not a repo test job: it is replayed here, clock by clock, on the real Python model
(sw/pemu/model.py, unmodified), with uio_in fed back from the Python core's own pins exactly as the page
feeds pemu.js. Compared on every clock: pin_out (16 bits) and pin_oe; on every host read: the read data;
every CHECK_EVERY clocks and at the end: the whole core state (the digest sw/tests/test_playground.py
compares). The sources are assembled again by pemu.asm and checked against pemu.js's words.

verdict() is the timing tool's verdict on one program as the page loads it (build.py imports it for the
precomputed verdicts, so the live and the precomputed ones are the same function).
"""
import json

from pemu import timing
from pemu.asm import AsmError, assemble
from pemu.model import Core

CHECK_EVERY = 8192
# The settings that change the timing tool's verdict (an anchor is any instruction that can stall, and
# autopull/autopush decide which ones can). X, Y and CRC are left as "any value the host sets".
TIMING_KEYS = ("autopull", "autopush", "pull_thresh", "push_thresh", "crc_in", "crc_out")
DIGEST_PARTS = ["pin_out", "pin_oe", "pin_late", "flags", "ctrl", "ctrl2", "bank", "imem_sel", "dma",
                "ram_addr", "sync1", "sync2", "pulses", "ram", "engines", "line decoders"]


def verdict(source, page_cfg):
    """sw/pemu/timing.py's verdict on one program with the page's engine settings."""
    cfg = {k: page_cfg[k] for k in TIMING_KEYS}
    for k in ("pull_thresh", "push_thresh"):
        cfg[k] = cfg[k] & 15 or 16            # the register's 0 means 16
    res = timing.analyse(assemble(source), timing.Cfg(**cfg))
    kind = ("none" if not res.writes_pins else "flagged" if res.flags else
            "incomplete" if not res.complete else "qualifies")
    flags = sorted({(f["line"], " ".join(f["src"].split(";")[0].split()), f["why"]) for f in res.flags})
    return {"cfg": cfg, "config": timing.Cfg(**cfg).text(), "kind": kind, "flags": [list(f) for f in flags]}


def live_verdict(req_json):
    """verdict() for the page, as JSON; an assembly error is reported, not raised."""
    req = json.loads(req_json)
    try:
        return json.dumps(verdict(req["source"], req["cfg"]))
    except AsmError as e:
        return json.dumps({"kind": "asm", "error": str(e)})


def digest(c):
    """The core's whole state, as sw/tests/test_playground.py's digest (without the read data) and play.js's."""
    e = [[g.pc, g.delay, g.x, g.y, g.isr, g.isr_cnt, g.osr, g.osr_cnt, g.crc, g.crc_x, g.time, g.divcnt,
          g.stalled, g.timed_out, g.rx_ovf, g.tx_ovf, g.armed, g.edge_lvl, g.to_cnt, g.wake,
          g.annul, g.pop_armed, g.page, ",".join(map(str, g.txf)), ",".join(map(str, g.rxf))]
         for g in c.engines]
    ln = [[n.cfg, n.bitinc, n.sample_at, n.stat, n.phase, n.prev_in, n.prev_lvl, n.seen,
           n.unlocked, n.quiet, n.run_val, n.run_len, n.stuff_pend, n.hold, n.rx_bit, n.rx_clk,
           n.rx_evt] for n in c.lines]
    ram = 0
    for i, w in enumerate(c.ram):
        ram = (ram * 31 + w + i) % 1000000007
    dch = [[ch.addr, ch.count, ch.rx, ch.legacy] for ch in c.dch]
    return json.dumps([c.pin_out, c.pin_oe, c.pin_late, c.flags, c.ctrl, c.ctrl2, c.bank,
                       c.imem_sel, dch, c.ram_addr, c.sync1, c.sync2, c.pulses, ram, e, ln],
                      separators=(",", ":"))


def _asm(source):
    if not source.strip():
        return None
    try:
        p = assemble(source)
    except AsmError as e:
        return {"error": str(e)}
    return {"code": p.code, "wrap": [p.wrap_bottom, p.wrap_top], "side": [p.side_count, p.side_pindir],
            "trap": p.trap}


def _state_diff(js, py):
    a, b = json.loads(js), json.loads(py)
    return [DIGEST_PARTS[i] for i in range(len(a)) if a[i] != b[i]]


def replay(req_json, progress=None):
    """Replay the page's recorded run on the Python model; stop at the first difference."""
    req = json.loads(req_json)
    out = {"asm": [], "total": req["clocks"], "setup": req["setup"]}
    for e, (src, js) in enumerate(zip(req["sources"], req["asm"])):
        py = _asm(src)
        out["asm"].append({"engine": e, "words": len(py["code"]) if py and "code" in py else None,
                           "same": py == js, "py": py, "js": js} if (py or js) else None)
    n = min(req["clocks"], req.get("cap") or req["clocks"])
    out["clocks"] = n
    c = Core()
    c.imem = [[0] * len(m) for m in c.imem]       # pemu.js starts its memories at zero, as the page shows them
    c.ram = [0] * len(c.ram)
    ops = req["ops"]                                # [clock, ui_in, we|re<<1|rc<<2|pre<<3, addr, wdata]
    times, vals = req["pins"]                       # pemu.js's pin_out | pin_oe << 16, as changes
    reads = dict((k, v) for k, v in req["reads"])   # clock -> read data pemu.js returned
    digests = dict((k, v) for k, v in req["digests"])
    ui, oi, j, nreads, ndig, first = 0xFF, 0, 0, 0, 0, None
    for k in range(n):
        we = re = rc = pre = False
        addr = wdata = 0
        if oi < len(ops) and ops[oi][0] == k:
            _, ui, f, addr, wdata = ops[oi]
            we, re, rc, pre = bool(f & 1), bool(f & 2), bool(f & 4), bool(f & 8)
            oi += 1
        oe = c.pin_oe
        uio = (((c.pin_out & oe) | ~oe) & 0xFF)     # play.js wires(): uio pins float high unless driven
        r = c.clock(ui, uio, we=we, re=re, rc=rc, addr=addr, wdata=wdata, pre=pre)
        v = c.pin_out | c.pin_oe << 16
        while j + 1 < len(times) and times[j + 1] <= k:
            j += 1
        if v != vals[j]:
            first = {"clock": k, "kind": "pins", "js": vals[j], "py": v}
            break
        if re:
            nreads += 1
            if reads.get(k) != r:
                first = {"clock": k, "kind": "read", "addr": addr, "js": reads.get(k), "py": r}
                break
        if k in digests:
            ndig += 1
            d = digest(c)
            if d != digests[k]:
                first = {"clock": k, "kind": "state", "parts": _state_diff(digests[k], d)}
                break
        if progress is not None and k % 20000 == 19999:
            progress(k + 1)
    # The words the Python core now holds must be the words pemu.asm assembled (a program over 64 words
    # goes in page by page: a loader that skipped the pages would leave the wrong program here).
    if first is None or first["clock"] >= req["setup"]:
        for e, a in enumerate(out["asm"]):
            if a and a["py"] and "code" in a["py"]:
                a["loaded"] = c.imem[e][:len(a["py"]["code"])] == a["py"]["code"]
    out.update({"match": first is None and all(a is None or (a["same"] and a.get("loaded", True)) for a in out["asm"]),
                "first": first, "reads": nreads, "digests": ndig, "changes": j + 1 if n else 0,
                "compared": first["clock"] + 1 if first else n})
    return json.dumps(out)
