"""Results table from docs/board-capture-2026-12-09/*.json."""
import glob, json, os, sys
d = sys.argv[1]
LABEL = {"i2c_100k": "push-pull copy, loopback, no ACK", "i2c_400k": "push-pull copy, loopback, no ACK",
         "onewire": "push-pull copy, loopback, no ACK", "dali": "push-pull copy, loopback, no ACK",
         "nec": "replayed (host-computed waveform, chip places each edge)",
         "dmx": "replayed (host-computed waveform, chip places each edge)"}
print("| protocol | setting | frames | sigrok verdict (stand-in) | payload match | timing vs model |")
print("|---|---|---|---|---|---|")
for f in sorted(glob.glob(os.path.join(d, "*.json"))):
    if f.endswith("manifest.json"):
        continue
    m = json.load(open(f))
    if "timing" not in m:
        continue
    t = m["timing"]
    for x in m["decoders"]:
        frames = len(x["got"])
        verdict = "clean" if not x["n_problems"] else f"{x['n_problems']} warnings"
        tim = (f"{t.get('within_1_sample', 0)}/{t['pairs']} edges within 1 sample ({t['ts_ns']:g} ns) "
               f"after {t.get('ppm', 0):+.1f} ppm fit; max {t.get('resid_max_ns', 0):.1f} ns")
        lab = LABEL.get(m["name"], "")
        print(f"| {x['name']} | {m['setting']}{' — ' + lab if lab else ''} | {frames} | {verdict} | "
              f"{'yes' if x['ok'] else 'NO'} | {tim} |")
