"""Check the Why and Write-up pages' SQUISH encoder (docs/site/play.js) against the round's reference encoder.

Runs play.js in node, then compares its symbol lengths and its flip times with stranger/inv-squish/ref.py for all 256
one-byte messages, the spec's two examples, and 240 longer messages drawn by ref.py's own messages().
Also press the write-up's buttons in Node and compare the displayed gaps for four ones and four zeros.
With --handin DIR it also plays every one-byte message through a sender hand-in (for example
stranger/inv-squish/handins/squish-tx-claude) on the chip model and compares each flip with the page.

Usage: docs/site/squish_check.py [--ref path/to/ref.py] [--handin DIR]
"""
import argparse, asyncio, importlib.util, json, random, subprocess, sys
from pathlib import Path

R = Path(__file__).resolve().parents[2]
JS = Path(__file__).with_name("play.js")


def load(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


def page(msgs):
    """The page's encoder, run by node on play.js itself: [lengths, flips] for each message."""
    src = ('const SQ = require(process.argv[1]).squish, M = JSON.parse(require("fs").readFileSync(0, "utf8"));'
           'process.stdout.write(JSON.stringify(M.map(m => [SQ.lengths(m), SQ.flips(m)])));')
    out = subprocess.run(["node", "-e", src, str(JS)], input=json.dumps(msgs), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def toy_gaps():
    """Run the actual click handlers with stand-ins for the three buttons and read the SVG length labels."""
    src = r"""
const trace = {}, buttons = ["1", "0", ""].map(value => ({
  value, addEventListener(event, fn) { this[event] = fn; }
}));
const toy = {querySelector: s => s === ".sq-trace" ? trace : {}, querySelectorAll: () => buttons};
global.document = {querySelector: () => null, getElementById: id => id === "wu-squish" ? toy : null};
require(process.argv[1]);
const gaps = () => Array.from(trace.innerHTML.matchAll(/<text class="length"[^>]*>(\d+)<\/text>/g), m => +m[1]);
const out = [gaps()];
for (const button of buttons.slice(0, 2)) {
  for (let i = 0; i < 4; i++) button.click();
  out.push(gaps());
  buttons[2].click();
  out.push(gaps());
}
console.log(JSON.stringify(out));
"""
    return json.loads(subprocess.check_output(["node", "-e", src, str(JS)], text=True))


def ref_flips(ref, msg):
    s = ref.encode([msg], random.Random(0), "nominal")
    f = [i for i in range(1, len(s)) if s[i] != s[i - 1]]
    return [t - f[0] for t in f]


async def handin(d, bytes_):
    sys.path.insert(0, str(R / "sw"))
    from pemu.bench import ModelBench
    H = load("handin", Path(d) / "handin.py")

    class Rec:
        def __init__(self): self.n, self.last, self.ch = 0, None, []
        def step(self, w):
            v = w & 1
            if v != self.last: self.ch.append(self.n); self.last = v
            self.n += 1
    b, r = ModelBench(), Rec(); b.monitor(r); await H.setup(b); await b.run(400)
    got = {}
    for x in bytes_:
        r.ch.clear(); await H.send(b, [x]); await H.finish(b); await b.run(300)
        got[x] = [t - r.ch[0] for t in r.ch] if r.ch else []
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default=str(R / "stranger/inv-squish/ref.py"))
    ap.add_argument("--handin")
    a = ap.parse_args()
    ref = load("squish_ref", a.ref)
    rng = random.Random(20261220)
    msgs = [[b] for b in range(256)] + [[240], [180], [255] * 16, [0] * 16]
    for _ in range(20):
        msgs += ref.messages(rng)
    js, bad = page(msgs), 0
    for m, (lens, fl) in zip(msgs, js, strict=True):
        if lens != ref.lengths(m) or fl != ref_flips(ref, m):
            bad += 1; print("differs", m, lens, ref.lengths(m))
    if js[256][1] != [0, 60, 125, 195, 270, 350, 410, 465, 515, 560, 600, 660]: bad += 1; print("the spec's [240] example differs")
    print(f"page vs ref.py: {len(msgs) - bad} of {len(msgs)} messages match (all 256 single bytes, the spec's two examples, {len(msgs) - 258} more)")
    # ref.py takes whole bytes. Each four-bit prefix ends at the sixth gap, including its snap.
    expected = [[], ref.lengths([0xF0])[:6], [], ref.lengths([0x00])[:6], []]
    toy = toy_gaps()
    if toy != expected:
        bad += 1
        print("write-up differs", toy, "expected", expected)
    else:
        print(f"write-up vs ref.py: 1111 {toy[1]}, 0000 {toy[3]}, starts and resets empty")
    if a.handin:
        got = asyncio.run(handin(a.handin, range(256)))
        hb = [x for x in range(256) if got[x] != js[x][1]]
        for x in hb[:5]: print("hand-in differs", x, got[x][:8], js[x][1][:8])
        print(f"page vs {Path(a.handin).name} on the chip model: {256 - len(hb)} of 256 bytes match, flip for flip")
        bad += len(hb)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
