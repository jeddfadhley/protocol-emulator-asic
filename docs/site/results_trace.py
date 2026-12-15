"""Record a thumbnail of every blind attempt's judged pin trace for the Results page.

    python3 docs/site/results_trace.py                       # draws 1 and 2, the sweep, Round 3 (this checkout)
    python3 docs/site/results_trace.py --root ROUND4 --suffix=-r4 jitter pjdl st7735 cjtag qi swim ir_rc5

Each attempt is run exactly as stranger/judge.py runs it: the same attempt.py, the same beacon-seeded random
generator, the reference model, and sigrok's unmodified decoder. The run must PASS by the judge's rule, or nothing is
recorded. Its clock count is kept beside the one in the published log (stranger/results*/<decoder>.log); four of
draw 1's attempts (lfast, morse, seven_segment, usb_power_delivery) were first judged on an earlier reference model and
now take up to 37 clocks more or fewer, with the same decoded texts. From the
trace this keeps, per decoder: a window of the decoder's own channels (one frame or so, starting at the first judged
annotation, as the clocks at which each pin toggles), and the first texts the decoder printed. Round 4's attempts live on the
stranger-round4 branch (stranger/<decoder>-r4/), so they are recorded from a checkout of that branch with --root.

The small checked-in file (results-traces.json) lets Pages build without the model or a decoder checkout.
"""
import asyncio
import importlib.util
import json
import os
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "results-traces.json"
EDGES = 32           # the window ends once its busiest channel has this many edges
LANES = 3
ROUND4 = ["jitter", "pjdl", "st7735", "cjtag", "qi", "swim", "ir_rc5", "ir_irmp"]   # counted from stranger-round4, not from here
LOGS = ["results-round4", "results-round3", "results-sweep", "results2", "results"]   # the latest round that judged it


def edges_of(samples, bits):
    """Per bit: its first level and the clocks at which it changes."""
    mask = 0
    for b in bits:
        mask |= 1 << b
    first, prev, out = samples[0], samples[0] & mask, {b: [] for b in bits}
    for n, v in enumerate(samples):
        v &= mask
        if v != prev:
            diff = v ^ prev
            for b in bits:
                if diff >> b & 1:
                    out[b].append(n)
            prev = v
    return {b: ((first >> b) & 1, out[b]) for b in bits}


def window(edges, start, end):
    """A stretch of activity from `start`: until the busiest channel has EDGES edges or the pins go quiet."""
    times = sorted(t for _, ts in edges.values() for t in ts)
    after = [t for t in times if t >= start] or times
    if not after:
        return 0, end
    count, gaps, last, stop = {b: 0 for b in edges}, [], after[0], after[-1]
    owner = sorted((t, b) for b, (_, ts) in edges.items() for t in ts if t >= after[0])
    for t, b in owner:
        gap = t - last
        if len(gaps) >= 8 and gap > 8 * sorted(gaps)[len(gaps) // 2] and gap > 0:
            stop = last
            break
        if gap:
            gaps.append(gap)
        count[b] += 1
        last = stop = t
        if count[b] >= EDGES:
            break
    pad = max(1, (stop - after[0]) // 16)
    return max(0, after[0] - pad), min(end, stop + pad)


def lane(level, ts, a, b):
    """[level at the window's left edge, clocks (from the window's start) at which the pin toggles]."""
    return [level ^ (sum(1 for t in ts if t < a) & 1), [t - a for t in ts if a <= t <= b]]


def capture(job):
    root, proto, suffix = job
    root = Path(root)
    spec = importlib.util.spec_from_file_location("stranger_judge", root / "stranger/judge.py")
    judge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(judge)                      # puts root/sw on sys.path
    from pemu import sigrok
    from pemu.bench import ModelBench
    name = proto + suffix
    spec = importlib.util.spec_from_file_location(f"attempt_{proto}", root / "stranger" / name / "attempt.py")
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    rng = random.Random(f"{name}:{judge.beacon_for(name)}")
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    want = list(asyncio.run(att.scenario(b, rng)))
    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE,
                        getattr(att, "OPTIONS", {}), getattr(att, "STACK", ()))
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [d for ss, es, nm, kind, d in res if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    if got != want or bad:
        raise ValueError(f"{name}: not a PASS by the judge's rule")
    log = next((root / "stranger" / d / f"{name}.log" for d in LOGS if (root / "stranger" / d / f"{name}.log").exists()), None)
    logged = int(re.search(r"\((\d+) clocks", log.read_text()).group(1)) if log else None
    chans = list(att.CHANNELS.items())
    edges = edges_of(tr.samples, [bit for _, bit in chans])
    judged = [ss for ss, es, nm, kind, d in res if kind == "ann" and d[0] == att.ANNOTATION]
    a, z = window(edges, judged[0] if judged else 0, len(tr.samples) - 1)
    live = [(ch, bit) for ch, bit in chans if any(a <= t <= z for t in edges[bit][1])]
    keep = sorted(live, key=lambda cb: -sum(a <= t <= z for t in edges[cb[1]][1]))[:LANES]
    lanes = [[ch] + lane(*edges[bit], a, z) for ch, bit in chans if (ch, bit) in keep]
    src = (Path(sigrok.decoders_dir()) / att.DECODER / "pd.py").read_text()
    tags = re.search(r"tags\s*=\s*\[([^\]]*)\]", src)
    longname = re.search(r"longname\s*=\s*'([^']*)'", src)
    return proto, dict(
        dir=name, decoder=att.DECODER, clocks=b.cycles, logged=logged, log=str(log.relative_to(root)) if log else None,
        longname=longname.group(1) if longname else att.DECODER,
        tags=re.findall(r"'([^']*)'", tags.group(1)) if tags else [],
        annotation=att.ANNOTATION, texts=len(got), said=[s[:40] for s in got[:6]],
        window=[a, z], channels=len(chans), lanes=lanes)


def default_names(root):
    import importlib.util as u
    spec = u.spec_from_file_location("stranger_judge", Path(root) / "stranger/judge.py")
    judge = u.module_from_spec(spec)
    spec.loader.exec_module(judge)
    drawn = [ln.split(". ", 1)[1].strip() for f in ("draw.txt", "draw2.txt") for ln in open(Path(root) / "stranger" / f)
             if ". " in ln and ln.split(".")[0].strip().isdigit()]
    return [n for n in drawn + judge.sweep_names() + judge.round3_names() if n not in ROUND4]


if __name__ == "__main__":
    args, root, suffix, jobs = sys.argv[1:], HERE.parents[1], "", 2
    while args and args[0].startswith("--"):
        key, _, val = args.pop(0).partition("=")
        val = val or args.pop(0)
        if key == "--root":
            root = Path(val).resolve()
        elif key == "--suffix":
            suffix = val
        elif key == "--jobs":
            jobs = int(val)
    names = args or default_names(root)
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    names = [n for n in names if (root / "stranger" / (n + suffix) / "attempt.py").exists()]
    with ProcessPoolExecutor(jobs) as pool:
        futures = {n: pool.submit(capture, (str(root), n, suffix)) for n in names}
        for n, fut in futures.items():
            try:
                proto, rec = fut.result()
            except Exception as e:                       # not recorded; the page shows no trace for it
                print(f"{n}: SKIPPED ({e!r})", flush=True)
                continue
            data[proto] = rec
            print(f"{proto}: {rec['clocks']} clocks, {len(rec['lanes'])} lanes, {rec['said'][:2]}", flush=True)
            OUT.write_text(json.dumps(dict(sorted(data.items())), separators=(",", ":")) + "\n")
