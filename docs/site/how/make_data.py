"""Record the data behind the four HOW-page figures (how.js) from the chip's Python reference model (sw/pemu).

    python3 make_data.py            # writes how-data.json next to this file
    python3 make_data.py --check    # records again and compares with the file; exits 1 on any difference

Deterministic: no random numbers, no clock. REPO is the worktree whose model and programs are used (--repo PATH).
  uart    sw/programs/uart_tx.pasm, CLKDIV 4, one run per byte 0..255; tick 0 is the tick on which `pull` completes
  branchy docs/site/scrolly_branchy.pasm (not shipped), same model, same configuration
  maple   stranger/maple_bus/maple_tx.pasm fed the frame of docs/site/maple-frame.json, and that frame with every value
          of its last byte: the checksum unit's register after each bit, and the checksum the program sends
"""
import contextlib, io, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(sys.argv[sys.argv.index("--repo") + 1]) if "--repo" in sys.argv else HERE.parents[2]
sys.path.insert(0, str(REPO / "sw"))
from pemu.asm import assemble_file                                           # noqa: E402
from pemu.model import Core, A_PIN_SET, A_CTRL, R_FIFO, engine_base          # noqa: E402
from pemu.host import ModelHost, EngineConfig, setup_writes, ctrl            # noqa: E402
from pemu.scenarios import program, UART_TX_PIN                              # noqa: E402
from pemu.timing import main as timing_main                                  # noqa: E402

DIV = 4
CPT = DIV + 1
TICKS = 90
SHOWN = [0x41, 0x37, 0x55]          # bytes whose every register is recorded tick by tick
BRANCHY = REPO / "docs/site/scrolly_branchy.pasm"
MAPLE = REPO / "stranger/maple_bus/maple_tx.pasm"


def listing(prog):
    rows = []
    for addr, (ln, text) in enumerate(prog.lines):
        text = re.sub(r"\s+", " ", text).strip()
        m = re.match(r"(.*?)\s*\[(\d+)\]$", text)
        rows.append({"addr": addr, "line": ln, "text": text, "wait": int(m[2]) if m else 0,
                     "pinwrite": bool(re.match(r"(set|out|mov) pins\b", text))})
    return rows


def uart_run(byte, prog, full=False):
    core = Core(); host = ModelHost(core)
    cfg = EngineConfig(clkdiv=DIV, out_base=UART_TX_PIN, set_base=UART_TX_PIN, set_count=1, out_right=True, x=7)
    host.apply(setup_writes(0, prog, 0, cfg))
    host.write(A_PIN_SET, 1 << UART_TX_PIN)
    host.write(engine_base(0) + R_FIFO, byte)
    host.write(A_CTRL, ctrl(enable=1, restart=1))
    e = core.engines[0]
    snap = lambda: dict(pc=e.pc, delay=e.delay, x=e.x, y=e.y, osr=e.osr, osr_cnt=e.osr_cnt, fifo=list(e.txf))
    pre, pins = [], []
    for _ in range(CPT * (TICKS + 3)):
        pre.append(snap()); core.clock()
        pins.append(core.outputs()[2] >> (UART_TX_PIN - 8) & 1)
    tick0 = next(c for c in range(1, len(pre)) if pre[c]["pc"] != 0) - 1
    owner, exe, after, level, cur = [], [], [], [], None
    for n in range(TICKS):
        c = tick0 + n * CPT
        run = pre[c]["delay"] == 0
        if run:
            cur = pre[c]["pc"]
        # a tick on which the engine is stalled at `pull` with an empty FIFO executes nothing
        stalled = run and pre[c + CPT]["pc"] == pre[c]["pc"] and pre[c + CPT]["delay"] == 0 and prog.lines[cur][1].split()[0] == "pull"
        owner.append(cur); exe.append(int(run and not stalled)); after.append(pre[c + 1]); level.append(pins[c])
        assert all(pins[c + k] == pins[c] for k in range(CPT)), "the pin changed between ticks"
    out = {"byte": byte, "owner": "".join(chr((65 if x else 97) + o) for o, x in zip(owner, exe)),
           "edges": [n for n in range(TICKS) if level[n] != (level[n - 1] if n else 1)]}
    if full:
        out.update(init=pre[tick0], level=level, wait=[a["delay"] for a in after], x=[a["x"] for a in after], y=[a["y"] for a in after],
                   osr=[a["osr"] for a in after], osr_cnt=[a["osr_cnt"] for a in after], fifo=[len(a["fifo"]) for a in after])
    return out


def timing(path):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        timing_main([str(path)])
    return out.getvalue().splitlines()


def every_byte(prog):
    runs = [uart_run(b, prog) for b in range(256)]
    owners = sorted({r["owner"] for r in runs})
    return {"owners": owners, "idx": [owners.index(r["owner"]) for r in runs], "edges": [r["edges"] for r in runs]}


def maple_run(frame, prog, addr):
    core = Core(); host = ModelHost(core)
    cfg = EngineConfig(clkdiv=DIV, set_base=8, set_count=1, out_base=9, out_count=1, crc_out=True, crc_poly=0x0100, crc_init=0)   # as stranger/maple_bus/attempt.py
    host.apply(setup_writes(0, prog, 0, cfg))
    host.write(A_PIN_SET, (1 << 8) | (1 << 9))
    for i in range(0, len(frame), 2):
        host.write(engine_base(0) + R_FIFO, frame[i] << 8 | frame[i + 1])
    host.write(A_CTRL, ctrl(enable=1, restart=1))
    e = core.engines[0]
    bits, sent, left = [], None, False
    for _ in range(20000):
        pc, delay, cnt, crc = e.pc, e.delay, e.osr_cnt, e.crc
        core.clock()
        if pc != 0:
            left = True
        if delay == 0 and pc in addr["bit"] and e.osr_cnt == cnt + 1 and sent is None:
            bits.append(e.crc)                       # the register after this data bit went through it
        if delay == 0 and pc == addr["send"] and e.pc != pc:
            sent = e.osr >> 8                        # `mov osr, crc`: the byte the program is about to send
        if left and e.pc == 0 and e.delay == 0 and not e.txf and sent is not None:
            break
    else:
        raise AssertionError("the Maple frame did not finish")
    assert len(bits) == 8 * len(frame), (len(bits), len(frame))
    return bits, sent


def record():
    uart, branchy, maple = program("uart_tx"), assemble_file(str(BRANCHY)), assemble_file(str(MAPLE))
    tl = timing(REPO / "sw/programs/uart_tx.pasm")
    flagged = timing(BRANCHY)
    writes = sorted({1} | {9 + 8 * k for k in range(8)} | {73})
    assert any("tick 1" in l for l in tl) and any("tick 9 + 8k (k = 0..7)" in l for l in tl) and any("tick 73" in l for l in tl), "the timing tool's list changed"
    assert any("not flagged" in l for l in tl) and any("DATA CAN MOVE A PIN WRITE" in l for l in flagged)
    frame_file = json.loads((REPO / "docs/site/maple-frame.json").read_text())
    fields = [f for f in frame_file["fields"] if f["field"] != "checksum"]
    frame = [int(f["byte"], 16) for f in fields]
    ml = listing(maple)
    find = lambda text, nth=0: [r["addr"] for r in ml if r["text"].split(" ;")[0] == text][nth]
    addr = {"bit": {find("out pins, 1"), find("out x, 1")}, "send": find("mov osr, crc")}
    bits, sent = maple_run(frame, maple, addr)
    last = []
    for v in range(256):
        b, s = maple_run(frame[:-1] + [v], maple, addr)
        assert b[:8 * (len(frame) - 1)] == bits[:8 * (len(frame) - 1)]
        last.append({"bits": b[-8:], "sent": s})
    src = MAPLE.read_text().splitlines()
    quote = [next(re.sub(r"\s{2,}", "  ", l.strip()) for l in src if t in l) for t in ("mov crc, null", "out pins, 1", "out x, 1", "mov osr, crc")]
    return {
        "source": "Chronium's Python reference model (sw/pemu), CLKDIV 4; recorded by make_data.py",
        "ticks": TICKS,
        "uart": {"file": "sw/programs/uart_tx.pasm", "program": listing(uart), "timing": tl, "write_ticks": writes,
                 "runs": {str(b): uart_run(b, uart, True) for b in SHOWN}, "all": every_byte(uart)},
        "branchy": {"file": "docs/site/scrolly_branchy.pasm", "program": listing(branchy),
                    "flag": [l for l in flagged if "DATA CAN MOVE" in l or "decides on" in l], "all": every_byte(branchy)},
        "maple": {"file": "stranger/maple_bus/maple_tx.pasm", "frame_from": "docs/site/maple-frame.json", "seed": frame_file["seed"],
                  "fields": [{"field": f["field"], "byte": int(f["byte"], 16)} for f in fields],
                  "decoded_checksum": int(next(f["byte"] for f in frame_file["fields"] if f["field"] == "checksum"), 16),
                  "poly": 0x0100, "bits": bits, "sent": sent, "last": last, "lines": quote},
    }


def verify(d):
    """Facts the figures state, checked against the record."""
    u, br, m = d["uart"], d["branchy"], d["maple"]
    w = set(u["write_ticks"])
    assert len(u["all"]["owners"]) == 1, "the shipped program's line sequence depends on the byte"
    assert all(set(e) <= w for e in u["all"]["edges"]), "a shipped edge is off the listed write ticks"
    own = u["all"]["owners"][0]
    pinw = {r["addr"] for r in u["program"] if r["pinwrite"]}
    assert {n for n, ch in enumerate(own) if ch.isupper() and ord(ch) - 65 in pinw} == w, "pin-write ticks differ from the timing tool's list"
    assert len(br["all"]["owners"]) > 1 and len({tuple(e) for e in br["all"]["edges"]}) == 256
    for b in range(256):                      # a byte's level at the middle of each bit is the byte: the trace carries the data
        lv = lambda t, e=u["all"]["edges"][b]: 1 ^ (sum(1 for x in e if x <= t) & 1)
        assert sum(lv(13 + 8 * k) << k for k in range(8)) == b and lv(77) == 1
    for b, r in u["runs"].items():
        assert r["owner"] == own and r["edges"] == u["all"]["edges"][int(b)]
        assert all(v == 0 for v in r["y"]), "Y changes in uart_tx"
    # the checksum unit against arithmetic done here, two ways: a bit-serial CRC with the polynomial, and a plain XOR
    frame = [f["byte"] for f in m["fields"]]
    def crc16(data, poly=m["poly"], crc=0):
        seq = []
        for byte in data:
            for k in range(8):
                fb = (crc >> 15 & 1) ^ (byte >> (7 - k) & 1)      # this program sends each byte high bit first (OUT shifts left)
                crc = (crc << 1) & 0xFFFF
                crc ^= poly if fb else 0
                seq.append(crc)
        return seq
    def xor(data):
        v = 0
        for byte in data:
            v ^= byte
        return v
    assert m["bits"] == crc16(frame), "the model's register differs from a bit-serial CRC with x^8 + 1"
    assert [m["bits"][8 * i + 7] >> 8 for i in range(len(frame))] == [xor(frame[:i + 1]) for i in range(len(frame))]
    assert all(m["bits"][8 * i + 7] & 0xFF == 0 for i in range(len(frame)))
    assert m["sent"] == xor(frame) == m["decoded_checksum"], "checksum: model, XOR and the decoded capture disagree"
    for v, r in enumerate(m["last"]):
        assert r["sent"] == xor(frame[:-1] + [v]) == r["bits"][-1] >> 8 and r["bits"] == crc16(frame[:-1] + [v])[-8:], v
    assert m["last"][frame[-1]]["sent"] == m["sent"]
    # the repo's own crc_step gives the same register
    from pemu.model import crc_step
    c, seq = 0, []
    for byte in frame:
        for k in range(8):
            c = crc_step(c, m["poly"], byte >> (7 - k) & 1); seq.append(c)
    assert seq == m["bits"]
    # the toy's recording (if this machine has it) holds the same edges
    toy = (HERE.parent / "uart-all-bytes.json")
    if toy.exists():
        t = json.loads(toy.read_text())["programs"]
        assert all(t["shipped"]["bytes"][b]["edges"] == u["all"]["edges"][b] for b in range(256))
        assert all(t["branching"]["bytes"][b]["edges"] == br["all"]["edges"][b] for b in range(256))
        return "checked against the toy's recording too"
    return "toy recording not found, skipped"


if __name__ == "__main__":
    data = record()
    note = verify(data)
    text = json.dumps(data, separators=(",", ":")) + "\n"
    path = HERE / "how-data.json"
    if "--check" in sys.argv:
        same = path.exists() and path.read_text() == text
        print("how-data.json", "matches a fresh recording" if same else "DIFFERS from a fresh recording", "|", note)
        sys.exit(0 if same else 1)
    path.write_text(text)
    m = data["maple"]
    print(f"wrote {path.name} ({len(text)} bytes) | {note}")
    print("uart line sequences over 256 bytes:", len(data["uart"]["all"]["owners"]), "| branching:", len(data["branchy"]["all"]["owners"]))
    print("maple frame", " ".join(f"{f['byte']:02X}" for f in m["fields"]), "-> sent", f"{m['sent']:02X}", "| last byte 04 ->", f"{m['last'][4]['sent']:02X}")
