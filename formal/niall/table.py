"""Print the results table of a ni-all run (formal/niall/RULES.md).

    python3 formal/niall/table.py OUT [--counted true|false]"""
import argparse
import glob
import json
import os

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--counted", default="false")
a = ap.parse_args()
rows = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(a.out, "*.json")))]
counts = {}
print(f"Counted run: {a.counted}\n")
print("| program | verdict | k (half clocks) | solver s | wall s | helpers dropped | cover | harness sha256 | tool on this config | why |")
print("|---|---|---:|---:|---:|---:|---|---|---|---|")
for r in rows:
    counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    tool = "; ".join(f"{e['program']}: {'flagged' if e['tool_flagged'] else 'not flagged'}" for e in r.get("engines", []))
    print(f"| {r['job']} | {r['verdict']} | {r.get('k') or ''} | {r.get('solver_seconds', '')} | {r.get('wall_seconds', '')} "
          f"| {len(r.get('dropped_helpers', []))} | {r.get('cover', '')} | {(r.get('harness_sha256') or '')[:12]} | {tool} "
          f"| {r.get('why', '').replace('|', '/')} |")
print("\n" + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) + f" ({len(rows)} programs reported)")
