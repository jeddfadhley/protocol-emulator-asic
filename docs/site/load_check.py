"""Check the Demos page's "Load a new program" block (load.js) against the Python chip model.

For every program: load.js sends each message on the JavaScript model; this script runs the same program file through
its own host code (the hand-in's handin.py) on the Python model and compares every pin change, clock by clock, and
every host write. load.js's reader must return the message, and so must the two decoders the round was judged with.
Then: one chip that switches programs between messages, the judges' broken signals, and damaged programs, which must fail.

    python3 docs/site/load_check.py [MESSAGES PER PROGRAM, default 200]"""
import asyncio, importlib.util, json, random, subprocess, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(R / "sw"), str(R / "stranger/invented"), str(R / "docs/site")]
import front                                                        # noqa: E402
import invjudge                                                     # noqa: E402
from pemu.asm import assemble_file                                  # noqa: E402
from pemu.bench import ModelBench                                   # noqa: E402
from pemu.host import EngineConfig, reset_writes                    # noqa: E402

NODE = """const L=require(process.argv[1]),fs=require("fs"),J=JSON.parse(fs.readFileSync(0)),out=[];
for(const s of J.sessions){const c=new L.Chip(),r=[];let on=null;
 for(const [id,bytes] of s.sends){if(on!==id){L.load(c,id,(s.source||J.source)[id],!s.keep);on=id}
  const from=c.k,w=L.send(c,id,bytes),g=L.read(id,w);r.push({from,end:c.k,ok:g.ok,bytes:g.bytes,error:g.error||""})}
 out.push({r,times:c.times,vals:c.vals,writes:c.writes})}
const reads=J.reads.map(([id,runs,end])=>L.read(id,{runs,end}));
process.stdout.write(JSON.stringify({out,reads:reads.map(g=>({ok:g.ok,bytes:g.bytes}))}))"""
SOURCE = {k: v["source"] for k, v in front.load_programs().items()}
INV = {"squish": ("", R / "stranger/inv-squish"), "ordinal": ("f10b", None)}     # (protocol id, folder) as invjudge takes them
REF = {"squish": R / "stranger/inv-squish/ref.py", "ordinal": R / "stranger/inv/f10b/ref.py"}
ONE_MSG = {"short_message_gap", "gap_4us"}                         # faults that need two messages; the page sends one
PINS = {"uart": (12,), "squish": (0,), "ordinal": (0, 1, 2, 3)}
IDLE = {"uart": 1 << 12, "squish": 0, "ordinal": 15}


def node(**job):
    p = subprocess.run(["node", "-e", NODE, str(R / "docs/site/load.js")], input=json.dumps({"source": SOURCE, "reads": [], "sessions": [], **job}),
                       capture_output=True, text=True)
    if p.returncode:
        sys.exit(p.stderr)
    return json.loads(p.stdout)


class Uart:                                                         # stranger/example_uart/attempt.py's setup, message by message
    async def setup(b):
        cfg = EngineConfig(clkdiv=3, out_base=12, set_base=12, set_count=1, out_right=True, x=7)
        await b.setup(0, assemble_file(str(R / "sw/programs/uart_tx.pasm")), 0, cfg)
        await b.write(0x66, 1 << 12)
        await b.start(1)

    async def send(b, msg):
        await b.send(0, msg)


def handin(name):
    sp = importlib.util.spec_from_file_location(name, R / f"stranger/{front.LOAD_FROM[name]}/handin.py")
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


HOST = {"uart": Uart, "squish": handin("squish"), "ordinal": handin("ordinal")}
as_msg = lambda k, b: {"tag": b[0], "data": list(b[1:])} if k == "ordinal" else list(b)


async def python_run(session, js):
    """The same session on the Python model: (pin changes, host writes, level at each clock)."""
    b = ModelBench(); seen, writes, inner = [], [], b.write

    class Rec:
        def step(self, w):
            seen.append(w & 0x7FFF)
    b.monitor(Rec())

    async def write(a, v):
        writes.append([a, v]); await inner(a, v)
    b.write = write
    on = None
    for (k, data), r in zip(session["sends"], js["r"]):
        if on != k:
            if session.get("keep"):
                await b.apply(reset_writes(IDLE[k]))
            await HOST[k].setup(b); on = k
        assert b.cycles == r["from"], (k, b.cycles, r["from"])
        await HOST[k].send(b, as_msg(k, data))
        await b.run(r["end"] - b.cycles)
    ch = [[0, seen[0]]] + [[i, seen[i]] for i in range(1, len(seen)) if seen[i] != seen[i - 1]]
    return ch, writes, seen


def messages(rng, n):
    edge = ["A", " ", "~", "HELLO", "CHRONIUM", "AAAAAAAA", "        ", "~~~~~~~~", "@@@@@@@@", "UUUUUUUU", "zzzzzzzz", "a b", "!", "00000000", "12345678", "\"'<>&\\"]
    edge += [chr(c) for c in range(32, 127)]                       # every character the box accepts, alone
    return [list(map(ord, t)) for t in edge] + [[rng.randrange(32, 127) for _ in range(rng.randint(1, 8))] for _ in range(n - len(edge))]


def runs_of(samples, pins=range(16)):
    see = [sum((s >> p & 1) << i for i, p in enumerate(pins)) for s in samples]
    at = [0] + [i for i in range(1, len(see)) if see[i] != see[i - 1]] + [len(see)]
    return [[see[a], a, b - a] for a, b in zip(at, at[1:])]


async def main(n):
    bad = 0

    def line(ok, words):
        nonlocal bad
        bad += not ok; print(("ok    " if ok else "WRONG ") + words, flush=True)
    for k in SOURCE:
        msgs = messages(random.Random("load:" + k), n)
        S = [{"sends": [[k, m]]} for m in msgs]
        wave = host = back = judges = 0
        for s, m, js in zip(S, msgs, node(sessions=S)["out"]):
            ch, writes, seen = await python_run(s, js)
            wave += ch == [list(x) for x in zip(js["times"], js["vals"])] and len(ch) > 2
            host += writes == js["writes"]
            back += js["r"][0]["ok"] and js["r"][0]["bytes"] == m
            if k in INV:
                cap = [sum((w >> p & 1) << i for i, p in enumerate(PINS[k])) for w in seen[js["r"][0]["from"]:]]
                judges += invjudge.judge_capture(INV[k][0], cap, [as_msg(k, m)], inv=INV[k][1] and str(INV[k][1]))[0]
        t = len(msgs)
        line(wave == host == back == t and (k not in INV or judges == t), f"{k}: {t} messages; waveform equal on every clock {wave}, host writes equal {host}, "
             f"read back {back}" + (f", both judges' decoders agree {judges}" if k in INV else ""))
    # one chip, a new program before most messages: what the page does
    rng = random.Random("load:switch")
    sends = [[rng.choice(list(SOURCE)), [rng.randrange(32, 127) for _ in range(rng.randint(1, 8))]] for _ in range(60)]
    s = {"sends": sends, "keep": True}; js = node(sessions=[s])["out"][0]; ch, writes, _ = await python_run(s, js)
    line(ch == [list(x) for x in zip(js["times"], js["vals"])] and writes == js["writes"] and all(r["ok"] and r["bytes"] == m for r, (_, m) in zip(js["r"], sends)),
         f"one chip, {1 + sum(a[0] != b[0] for a, b in zip(sends, sends[1:]))} program loads, 60 messages: waveform equal on every clock and all read back")
    # the readers on the inventors' own signals: good ones at the edges of the timing rules, and broken ones
    for k, (f, inv) in INV.items():
        inv = inv and str(inv)
        ref = importlib.util.spec_from_file_location("ref_" + k, REF[k]); m = importlib.util.module_from_spec(ref); ref.loader.exec_module(m)
        good, broken, rng = [], [], random.Random("load:ref:" + k)
        for i in range(50):
            msg = [rng.randrange(256) for _ in range(rng.randint(1, 16))]
            good.append((msg, m.encode([as_msg(k, msg)], rng, rng.choice(m.CORNERS))))
            for name, mk in m.BROKEN.items():
                if name not in ONE_MSG:
                    broken.append((msg, mk([as_msg(k, msg)], rng)))
        got = node(reads=[[k, runs_of(w, range(len(m.WIRES))), len(w)] for _, w in good + broken])["reads"]
        g = sum(r["ok"] and r["bytes"] == b for r, (b, _) in zip(got, good)); j = sum(not r["ok"] or r["bytes"] != b for r, (b, _) in zip(got[50:], broken))
        agree = sum((r["ok"] and r["bytes"] == b) == bool(invjudge.judge_capture(f, w, [as_msg(k, b)], inv=inv)[0]) for r, (b, w) in zip(got, good + broken))
        line(g == 50 and j == len(broken) and agree == len(got), f"{k} reader on the inventor's signals: 50 good, {g} read; {len(broken)} from broken senders, {j} refused; same answer as the judges on {agree} of {len(got)}")
    # damaged programs: one number changed. Either check below must be able to say no.
    for k, old, new in [("uart", "jmp x--, bitloop [6]", "jmp x--, bitloop [5]"), ("squish", "jmp sym [3]", "jmp sym [2]"), ("squish", ".define Y12 6", ".define Y12 5"),
                        ("squish", "jmp sym [14]", "jmp sym [16]"), ("ordinal", "set pins,  7 [18]", "set pins,  7 [17]"), ("ordinal", "set y, 7", "set y, 6")]:
        assert old in SOURCE[k], old
        src = {**SOURCE, k: SOURCE[k].replace(old, new, 1)}; m = list(b"HELLO"); s = {"sends": [[k, m]], "source": src}
        js = node(sessions=[s])["out"][0]
        b = node(sessions=[{"sends": [[k, m]]}])["out"][0]
        ch, *_ = await python_run({"sends": [[k, m]]}, b)
        differs = ch != [list(x) for x in zip(js["times"], js["vals"])]; r = js["r"][0]; refused = not (r["ok"] and r["bytes"] == m)
        line(differs, f"damaged {k} ({old.strip()} -> {new.strip()}): waveform {'differs' if differs else 'EQUAL'}; reader {'refuses: ' + (r['error'] or 'wrong text') if refused else 'still reads it (inside the timing tolerance)'}")
    print(f"{bad} problem(s)")
    return bad

if __name__ == "__main__":
    sys.exit(1 if asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)) else 0)
