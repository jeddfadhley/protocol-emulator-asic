"""board-all: running units on the board (or its HDL stand-in) and judging them.

Called from sw/pemu/boardall.py (sim, board, judge, controls). The host
side is the same for both: the same command bytes in the same order. The
board is driven interactively over its USB-UART (pyserial); the simulation
(fpga/test/tb_rec.v under Verilator) gets them as a script.
"""

import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

from . import recplay as R
from .model import A_CTRL, A_CTRL2, A_IMEM_PAGE, A_IMEM_SEL, A_RAM_ADDR, A_RAM_DATA, IMEM_PAGES, IMEM_WORDS, PRAM_WORDS

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.dirname(HERE)
ROOT = os.path.dirname(SW)
SIM_FULL_WINDOWS = 8          # simulation only: longer runs simulate windows 0 and last
MAX_WINDOWS = 1024            # declared: 4,194,304 changes; more is a harness limit, reported


def _ba():
    from . import boardall
    return boardall


# ------------------------------------------------------------------ host command sequences

def spi_cmd(addr, words):
    """The bridge's 'S' command: one SPI write transaction (address, then
    16-bit words). Returns (bytes, reply length)."""
    tx = [addr & 0x7F]
    for w in words:
        tx += [w >> 8 & 0xFF, w & 0xFF]
    return b"S" + bytes([len(tx) >> 8, len(tx) & 0xFF]) + bytes(tx), len(tx)


def clear_cmds():
    """Every instruction-memory word of every engine and every packet-RAM
    word to 0, through the bridge (as any host would), so the board starts
    from the model's power-up state. Registers are reset by the run itself."""
    out = [spi_cmd(A_CTRL, [0]), spi_cmd(A_CTRL2, [0]), spi_cmd(A_IMEM_SEL, [7])]
    for page in range(IMEM_PAGES):
        out.append(spi_cmd(A_IMEM_PAGE, [page]))
        out.append(spi_cmd(0x00, [0] * IMEM_WORDS))
    out.append(spi_cmd(A_IMEM_PAGE, [0]))
    out.append(spi_cmd(A_RAM_ADDR, [0]))
    out.append(spi_cmd(A_RAM_DATA, [0] * PRAM_WORDS))
    return out


def window_cmds(T, w, reset_in=R.RESET_IN16):
    return R.cmd_setup(T, R.OUT_MASK, w * _ba().RECORDER_DEPTH, reset_in)


# ------------------------------------------------------------------ simulation (the board's stand-in)

SIM_SOURCES = ["fpga/test/tb_rec.v", "fpga/basys3/pemu_basys3_rec.v", "fpga/rtl/uart_spi_bridge.v"] + \
    [f"src/{f}" for f in ("project.v", "pe_spi.v", "pe_core.v", "pe_engine.v", "pe_fifo.v", "pe_dma.v",
                          "pe_mac.v", "pe_line.v", "pe_sram.v")]


def _nospace_root(scratch):
    """Verilator's make breaks on a space in a path: a symlink to the repo."""
    if " " not in ROOT:
        return ROOT
    link = os.path.join(scratch, "root")
    if os.path.islink(link):
        os.remove(link)
    os.symlink(ROOT, link)
    return link


def build_sim(scratch, defines=()):
    """Build the simulated board. `defines` are extra Verilog macros (the
    parity regression test, sw/tests/test_rec_parity.py, uses them)."""
    os.makedirs(scratch, exist_ok=True)
    root = _nospace_root(scratch)
    exe = os.path.join(scratch, "obj", "tb_rec")
    cmd = ["verilator", "--binary", "--timing", "-j", "4", "-O3", "-Wno-fatal", "-Wno-lint", "-Wno-style",
           "-DPEMU_LUTRAM", "-DPEMU_REC_SIM", *[f"-D{d}" for d in defines], f"-I{root}/src", "--top-module", "tb_rec",
           "-Mdir", os.path.join(scratch, "obj"), "-o", "tb_rec"] + [f"{root}/{s}" for s in SIM_SOURCES]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    return exe


def sim_unit(out, name, exe, windows=None, prog=None, keep=False, plus=()):
    """Run one unit on the simulated board. Writes OUT/<unit>/sim/ and returns the raw replies."""
    d = os.path.join(out, name)
    sd = os.path.join(d, "sim")
    os.makedirs(sd, exist_ok=True)
    info = json.load(open(os.path.join(d, "ref.json")))
    prog = prog if prog is not None else _ba().read_prog(out, name)
    T = info["clocks"]
    n_all = max(1, info["windows"])
    # The simulation is slow on long runs: past SIM_FULL_WINDOWS windows it runs
    # the first and the last only (the counts and CRCs still cover every clock).
    plan = list(range(n_all)) if n_all <= SIM_FULL_WINDOWS else [0, n_all - 1]
    if windows is not None:
        plan = list(range(windows))
    lines, expect = [], []

    def send(b, reply, what):
        if b:
            lines.append(("T " + b.decode()) if b.isascii() and b.decode().isprintable() and b" " not in b
                         else "B " + b.hex())
        if reply:
            lines.append(f"R {reply}")
            expect.append(what)

    send(b"v", 6, "ident")
    send(b"z", 1, "z")
    for e in prog:
        send(R.cmd_hex("w", e, 9), 0, None)
    send(b"q", R.STATUS_LEN + 2, "loaded")
    for w in plan:
        for b, n in clear_cmds():        # every run starts from cleared memories
            send(b, n, "clear")
        send(window_cmds(T, w, int(info.get("reset_in", "%04x" % R.RESET_IN16), 16)), 0, None)
        send(b"g", 1, "go")
        lines.append("W")
        send(b"q", R.STATUS_LEN + 2, f"status:{w}")
        n = max(0, min(_ba().RECORDER_DEPTH, info["events"] - w * _ba().RECORDER_DEPTH))
        for a in range(0, n, 1024):
            k = min(1024, n - a)
            send(R.cmd_hex("d", a << 16 | k, 8), 2 + k * R.DUMP_DIGITS, f"dump:{w}:{a}:{k}")
    lines.append("E")
    script = os.path.join(sd, "script.txt")
    with open(script, "w") as f:
        f.write("\n".join(lines) + "\n")
    replies = os.path.join(sd, "replies.txt")
    t0 = time.time()
    r = subprocess.run([exe, f"+script={script}", f"+out={replies}", *plus], capture_output=True, text=True)
    got = open(replies).read().split("\n")[:-1] if os.path.exists(replies) else []
    if len(got) != len(expect):
        raise RuntimeError(f"{name}: sim gave {len(got)} replies, {len(expect)} expected: {r.stdout[-500:]}")
    rec = _collect(list(zip(expect, got)), len(prog))
    if plan != list(range(n_all)):
        rec["window_plan"] = plan
    rec.update(stand_in="simulation (Verilator, fpga/test/tb_rec.v)", wall_s=round(time.time() - t0, 1))
    if not keep:
        os.remove(script)
    return rec


def _collect(pairs, n_prog):
    """Turn (what, reply) pairs into a run record."""
    rec = dict(ident=None, loaded=None, windows=[])
    cur = {}
    for what, s in pairs:
        if what == "ident":
            rec["ident"] = s
        elif what == "loaded":
            rec["loaded"] = R.parse_status(s)["loaded"]
        elif what.startswith("status:"):
            cur = dict(window=int(what.split(":")[1]), status=R.parse_status(s), entries=[])
            rec["windows"].append(cur)
        elif what.startswith("dump:"):
            _, w, a, k = what.split(":")
            cur["entries"] += R.parse_dump(s, int(k))
        elif what == "clear":
            pass
    rec["prog_entries"] = n_prog
    return rec


# ------------------------------------------------------------------ the board

class Board:
    """The Basys 3 running pemu_basys3_rec over its USB-UART (1,000,000 baud)."""

    def __init__(self, port, baud=1_000_000):
        import serial
        self.s = serial.Serial(port, baud, timeout=5)
        self.s.reset_input_buffer()

    def x(self, data, n):
        self.s.write(data)
        got = self.s.read(n) if n else b""
        if len(got) != n:
            raise TimeoutError(f"board: {len(got)} of {n} reply bytes")
        return got

    def status(self):
        return R.parse_status(self.x(b"q", R.STATUS_LEN + 2))


def board_unit(out, name, board):
    d = os.path.join(out, name)
    info = json.load(open(os.path.join(d, "ref.json")))
    prog = _ba().read_prog(out, name)
    T = info["clocks"]
    t0 = time.time()
    rec = dict(ident=board.x(b"v", 6).decode(), windows=[])
    board.x(b"z", 1)
    chunk = b"".join(R.cmd_hex("w", e, 9) for e in prog)
    board.s.write(chunk)
    rec["loaded"] = board.status()["loaded"]
    w, depth = 0, _ba().RECORDER_DEPTH
    while True:
        for b, n in clear_cmds():        # every run starts from cleared memories
            board.x(b, n)
        board.s.write(window_cmds(T, w, int(info.get("reset_in", "%04x" % R.RESET_IN16), 16)))
        board.x(b"g", 1)
        t_go = time.time()
        while True:
            st = board.status()
            if st["state"] == 4:
                break
            if time.time() - t_go > 30:          # the longest run is 2 s (CLOCK_CAP at 50 MHz)
                raise TimeoutError(f"window {w}: run not done after 30 s (state {st['state']})")
            time.sleep(0.05)
        n = min(depth, max(0, st["events"] - w * depth))
        ents = []
        for a in range(0, n, 1024):
            k = min(1024, n - a)
            ents += R.parse_dump(board.x(R.cmd_hex("d", a << 16 | k, 8), 2 + k * R.DUMP_DIGITS), k)
        rec["windows"].append(dict(window=w, status=st, entries=ents))
        w += 1
        if st["events"] <= w * depth or w >= MAX_WINDOWS:
            break
    rec.update(prog_entries=len(prog), stand_in=None, wall_s=round(time.time() - t0, 1))
    return rec


# ------------------------------------------------------------------ judging

def _diff_text(t, want, got):
    if want is None or got is None:
        return f"clock {t}: board {got if got is None else hex(got)}, model {want if want is None else hex(want)}"
    d = (want ^ got)
    names = []
    for lo, nm in ((0, "uio_oe"), (8, "uio_out"), (16, "uo_out"), (24, "uio_in"), (32, "ui_in")):
        if d >> lo & 0xFF:
            names.append(f"{nm} {got >> lo & 0xFF:02x} (model {want >> lo & 0xFF:02x})")
    return f"clock {t}: " + ", ".join(names)


def judge_record(info, ref_ev, rec):
    """Verdict of one run against the reference. Returns a dict."""
    depth = _ba().RECORDER_DEPTH
    problems = []
    first = None
    if rec.get("loaded") != rec["prog_entries"]:
        problems.append(f"player holds {rec.get('loaded')} entries, program has {rec['prog_entries']}")
    need = max(1, -(-len(ref_ev) // depth))
    plan = rec.get("window_plan") or list(range(min(need, MAX_WINDOWS)))
    ran = [w["window"] for w in rec["windows"]]
    if any(w not in ran for w in plan):
        problems.append(f"{len(rec['windows'])} windows run, {need} needed")
    compared = 0
    first_clock = first_index = None
    for win in rec["windows"]:
        st, w = win["status"], win["window"]
        tag = f"window {w}: "
        if st["state"] != 4:
            problems.append(tag + f"run not done (state {st['state']})")
        if st["underrun"]:
            problems.append(tag + "player underrun (harness fault)")
        if st["prog_err"]:
            problems.append(tag + "player program error (harness fault)")
        if st["clocks"] != info["clocks"]:
            problems.append(tag + f"{st['clocks']} clocks recorded, {info['clocks']} expected")
        if f"{st['crc_in']:08x}" != info["crc_in"]:
            problems.append(tag + f"input CRC {st['crc_in']:08x}, played inputs should give {info['crc_in']}")
        if f"{st['crc_out']:08x}" != info["crc_out"]:
            problems.append(tag + f"output CRC {st['crc_out']:08x}, model {info['crc_out']}")
        if st["events"] != len(ref_ev):
            problems.append(tag + f"{st['events']} changes, model {len(ref_ev)}")
        want = ref_ev[w * depth:(w + 1) * depth]
        got = win["entries"]
        for k in range(max(len(want), len(got))):
            a = want[k] if k < len(want) else None
            b = got[k] if k < len(got) else None
            if a != b:
                if first is None:
                    t = (a or b)[0]
                    first_clock, first_index = (min(a[0], b[0]) if a and b else t), w * depth + k
                    first = _diff_text(t, a and a[1], b and b[1]) + f" (change {w * depth + k})"
                    if a and b and a[0] != b[0]:
                        # compare the two pin states at the earlier of the two clocks
                        i = w * depth + k
                        if b[0] < a[0]:
                            model_now = ref_ev[i - 1][1] if i else None
                            d = _diff_text(b[0], model_now, b[1])
                        else:
                            board_now = got[k - 1][1] if k else None
                            d = _diff_text(a[0], a[1], board_now)
                        first = (f"change {i}: board changes at clock {b[0]}, model at clock {a[0]}: " + d)
                problems.append(tag + f"entries differ from change {w * depth + k}")
                break
        compared += min(len(want), len(got))
    harness = [p for p in problems if "harness fault" in p or "windows run" in p or "player holds" in p]
    verdict = "PASS" if not problems else ("HARNESS FAULT" if problems == harness else "FAIL")
    return dict(verdict=verdict, problems=problems, first_difference=first, first_clock=first_clock,
                first_index=first_index, changes_compared=compared,
                changes=len(ref_ev), clocks=info["clocks"])


def judge_unit(out, name, rec, ref=None):
    info = json.load(open(os.path.join(out, name, "ref.json")))
    ref = ref or _ba().load_ref(out, name)
    ev = R.events(ref["in_t"], ref["in_v"], ref["out_t"], ref["out_v"], ref["T"])
    return judge_record(info, ev, rec)


# ------------------------------------------------------------------ witness files

def ref_record(out, name):
    """The reference as stored in a witness: what the model says the board
    must record (every change, clock, CRCs), from OUT/<unit>/ref.pkl.gz."""
    info = json.load(open(os.path.join(out, name, "ref.json")))
    ref = _ba().load_ref(out, name)
    ev = R.events(ref["in_t"], ref["in_v"], ref["out_t"], ref["out_v"], ref["T"])
    keep = ("unit", "group", "author", "protocol", "status", "seed", "reset_in", "clocks", "loaded", "ran",
            "in_changes", "out_changes", "prog_entries", "events", "windows", "crc_in", "crc_out",
            "ref_sha256")
    info = {k: info.get(k) for k in keep}
    info["status"] = _ba().clean(info["status"] or "")
    return dict(info=info, events=[[t, f"{v:010x}"] for t, v in ev])


def _save_gz_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    import gzip
    with gzip.GzipFile(path, "wb", mtime=0) as f:
        f.write(json.dumps(obj, separators=(",", ":")).encode())


def _load_gz_json(path):
    import gzip
    with gzip.open(path, "rb") as f:
        return json.loads(f.read())


def witness_diff(ref_file, rec_file):
    """Number of problems judge_record finds: 0 = the board equals the model."""
    ref = _load_gz_json(ref_file)
    rec = _load_gz_json(rec_file) if rec_file.endswith(".gz") else json.load(open(rec_file))
    ev = [(t, int(v, 16)) for t, v in ref["events"]]
    for w in rec["windows"]:
        w["entries"] = [tuple(x) for x in w["entries"]]
    return len(judge_record(ref["info"], ev, rec)["problems"])


def write_witness(out, folder, names, source, units, ledger, title, summary, notes=()):
    """A witness folder (sw/pemu/witness.py format) for the units in `names`
    run by `source` ("board" or "sim"). One limit per unit: the number of
    differences from the model must be 0."""
    from .witness import Witness
    w = Witness(folder, title, summary, ledger, notes=notes, replace=False)
    w.command("python3 -m pemu.boardall ref OUT --set ...   # the model runs (references)")
    w.command(f"python3 -m pemu.boardall {source} OUT ...    # the runs")
    w.command("python3 -m pemu.boardall judge OUT --witness DIR")
    by = {u.name: u for u in units}
    table = ["unit | authors | protocol | clocks | changes | result", "---|---|---|---:|---:|---"]
    for u in units:
        p = os.path.join(out, u.name, "ref.json")
        if not os.path.exists(p):
            continue
        info = json.load(open(p))
        rp = os.path.join(out, u.name, f"{source}_result.json")
        if not info.get("fits"):
            verdict = "excluded: " + (info.get("excluded") or info.get("status") or "")
        elif os.path.exists(rp):
            verdict = json.load(open(rp))["verdict"]
        else:
            verdict = "not run"
        table.append(_ba().clean(f"{u.name} | {u.author} | {u.protocol or '-'} | {info.get('clocks') or 0:,} | "
                                 f"{info.get('events') or 0:,} | {verdict}"))
    w.add_text("units.md", "\n".join(table) + "\n")
    for name in names:
        recp = os.path.join(out, name, f"{source}_record.json.gz")
        rp = os.path.join(out, name, f"{source}_result.json")
        if not os.path.exists(rp):
            continue
        res = json.load(open(rp))
        if res["verdict"] == "HARNESS FAULT" or not os.path.exists(recp):
            w.add_text(f"units/{name}/harness-fault.json", json.dumps(res, indent=1) + "\n")
            w.note(f"{name}: harness fault, not judged ({'; '.join(res.get('problems', []))[:200]})")
            continue
        _save_gz_json(w.path(f"units/{name}/ref.json.gz"), ref_record(out, name))
        w.add_file(recp, f"units/{name}/record.json.gz")
        plan = _load_gz_json(recp).get("window_plan")
        if plan:
            w.note(f"{name}: windows {plan} only (simulation); counts and CRCs cover every clock")
        if res.get("divergence"):
            w.add_text(f"units/{name}/first-divergence.json", json.dumps(res["divergence"], indent=1) + "\n")
        u = by.get(name)
        w.limit(f"{name}: differences from the model", lo=0, hi=0, unit="",
                source=f"{u.group if u else '?'} / {u.author if u else '?'}",
                measure_spec={"kind": "boardall_diff", "file": f"units/{name}/record.json.gz",
                              "ref": f"units/{name}/ref.json.gz"},
                note=res.get("first_difference") or "")
    return w.finish()


# ------------------------------------------------------------------ CLI

def main(a, units):
    ba = _ba()
    out = a.out
    names = [u.name for u in units if os.path.exists(os.path.join(out, u.name, "ref.json"))]
    if a.cmd == "sim":
        import concurrent.futures as cf
        scratch = os.environ.get("BOARDALL_SIM_BUILD") or os.path.join(out, "_simbuild")
        exe = build_sim(scratch)
        json.dump(dict(stand_in="simulation: Verilator, fpga/test/tb_rec.v around pemu_rec_top "
                                "(the board top without the PLL and pads)",
                       tool_commit=_git_head()), open(os.path.join(out, "sim_ledger.json"), "w"), indent=1)
        names = [n for n in names if os.path.exists(os.path.join(out, n, "ref.json"))]

        def one(name):
            info = json.load(open(os.path.join(out, name, "ref.json")))
            if not info.get("fits", False):
                return name, dict(verdict="EXCLUDED", why=info.get("excluded") or "no fitting reference")
            p = os.path.join(out, name, "sim_result.json")
            if os.path.exists(p):
                return name, json.load(open(p))
            try:
                rec = sim_unit(out, name, exe)
                _save_gz_json(os.path.join(out, name, "sim_record.json.gz"), rec)
                res = judge_unit(out, name, rec)
                res["wall_s"] = rec["wall_s"]
                if res["verdict"] != "PASS" and res.get("first_clock") is not None:
                    res["divergence"] = divergence(out, name, units, res, rec)
            except Exception as ex:  # noqa: BLE001
                res = dict(verdict="HARNESS FAULT", problems=[f"{type(ex).__name__}: {ex}"])
            json.dump(res, open(p, "w"), indent=1)
            return name, res
        with cf.ThreadPoolExecutor(a.j) as ex:
            for name, res in ex.map(one, names):
                print(f"{name:44s} {res['verdict']:14s} {res.get('first_difference') or ''} "
                      f"{'; '.join(res.get('problems', [])[:2])}", flush=True)
        return 0
    if a.cmd == "board":
        return board_run(a, out, names, units)
    if a.cmd == "judge":
        src = a.source or "board"
        done = [n for n in names if os.path.exists(os.path.join(out, n, f"{src}_record.json.gz"))]
        if a.witness:
            lp = a.ledger or os.path.join(out, f"{src}_ledger.json")
            ledger = dict(json.load(open(lp))) if os.path.exists(lp) else {}
            v = write_witness(out, a.witness, done, src, units, ledger,
                              ("SIMULATION STAND-IN, not a board run. " if src == "sim" else "")
                              + "board-all: every program on the Basys 3, edge for edge with the model",
                              "Trace-based lockstep co-simulation: each unit's inputs played into the chip "
                              "from block RAM at 50 MHz, every output change recorded with its clock "
                              "number, compared with the Python model's trace.")
            print("witness verdict:", v)
        return 0
    if a.cmd == "controls":
        return controls(out, units, a.only.split(",")[0] if a.only else "s-uart_tx")
    raise SystemExit(f"unknown command {a.cmd}")


def _git_head():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True).stdout.strip()
    except OSError:
        return ""


def board_run(a, out, names, units):
    """The run on the board: every included unit, in list order. A unit that
    already has a PASS or FAIL result is never run again; a unit whose last
    attempt was a harness fault is run again (the ledger says so)."""
    import hashlib
    if not a.port or not a.bit:
        raise SystemExit("board: --port and --bit (the .bit file programmed into the board) are required")
    ledger_p = os.path.join(out, "board_ledger.json")
    led = json.load(open(ledger_p)) if os.path.exists(ledger_p) else dict(sessions=[])
    led.update(bitstream=dict(file=os.path.basename(a.bit),
                              sha256=hashlib.sha256(open(a.bit, "rb").read()).hexdigest()),
               tool_commit=_git_head(), board="Digilent Basys 3 (XC7A35T), pemu_basys3_rec, 50 MHz")
    led["sessions"].append(dict(started=time.strftime("%Y-%m-%d %H:%M:%S %Z"), note=a.note or "",
                                port=os.path.basename(a.port)))
    json.dump(led, open(ledger_p, "w"), indent=1)
    b = Board(a.port)
    ident = b.x(b"v", 6)
    if ident != b"vrec1k":
        raise SystemExit(f"board: the board answers {ident!r} to 'v', not b'vrec1k': "
                         "wrong bitstream or port (harness fault, nothing run)")
    faults_in_row = 0
    for name in names:
        info = json.load(open(os.path.join(out, name, "ref.json")))
        if not info.get("fits", False):
            continue
        rp = os.path.join(out, name, "board_result.json")
        if os.path.exists(rp) and json.load(open(rp))["verdict"] in ("PASS", "FAIL"):
            continue
        try:
            rec = board_unit(out, name, b)
        except Exception as ex:  # noqa: BLE001  link errors: harness fault, kept
            res = dict(verdict="HARNESS FAULT", problems=[f"{type(ex).__name__}: {ex}"])
            json.dump(res, open(rp, "w"), indent=1)
            print(f"{name:44s} HARNESS FAULT {ex}", flush=True)
            faults_in_row += 1
            if faults_in_row >= 3:
                raise SystemExit("board: three harness faults in a row; stopped (check the USB link)")
            b = Board(a.port)
            continue
        faults_in_row = 0
        _save_gz_json(os.path.join(out, name, "board_record.json.gz"), rec)
        res = judge_unit(out, name, rec)
        if res["verdict"] != "PASS" and res.get("first_clock") is not None:
            res["divergence"] = divergence(out, name, units, res, rec)
        res["wall_s"] = rec["wall_s"]
        json.dump(res, open(rp, "w"), indent=1)
        print(f"{name:44s} {res['verdict']} {res.get('first_difference') or ''}", flush=True)
    if a.witness:
        a.source = "board"
        return main_judge(a, out, names, units)
    return 0


def main_judge(a, out, names, units):
    a.cmd = "judge"
    return main(a, units)


def controls(out, units, name, alt="s-uart_tx_timing"):
    """Negative controls: each must FAIL. Uses OUT/<name> (and OUT/<alt>)."""
    import copy
    import gzip
    import pickle
    ba = _ba()
    scratch = os.environ.get("BOARDALL_SIM_BUILD") or os.path.join(out, "_simbuild")
    exe = build_sim(scratch)
    info = json.load(open(os.path.join(out, name, "ref.json")))
    ref = ba.load_ref(out, name)
    ev = R.events(ref["in_t"], ref["in_v"], ref["out_t"], ref["out_v"], ref["T"])
    good = sim_unit(out, name, exe)
    rows = []

    def row(what, res, want_clock=None):
        ok = res["verdict"] != "PASS"
        if want_clock is not None and res.get("first_clock") != want_clock:
            ok = False
        rows.append(dict(control=what, verdict=res["verdict"], first=res.get("first_difference"),
                         first_clock=res.get("first_clock"), control_ok=ok))

    base = judge_record(info, ev, good)
    rows.append(dict(control="none (the real run)", verdict=base["verdict"], first=base["first_difference"],
                     control_ok=base["verdict"] == "PASS"))
    # C1: the model altered: one output bit flipped at one clock (PinBench selftest)
    k = ev[len(ev) // 2][0] + 3
    u = next(x for x in units if x.name == name)
    b, _ = ba.run_unit(u, selftest=(k, 1 << 16))
    ev1 = R.events(list(b.in_t), list(b.in_v), list(b.out_t), list(b.out_v), b.cycles)
    info1 = dict(info)
    info1["crc_in"], co = [f"{x:08x}" for x in R.crcs(list(b.in_t), list(b.in_v), list(b.out_t), list(b.out_v), b.cycles)]
    info1["crc_out"] = co
    row(f"model's uo_out[0] flipped at clock {k}", judge_record(info1, ev1, good), k)
    # C2: the board faulty: uo_out[0] flipped as the recorder sees it, at clock k (simulation)
    g = sim_unit(out, name, exe, plus=(f"+glitch={k}",))
    row(f"board's uo_out[0] flipped at clock {k} (fault injected in the simulated board)",
        judge_record(info, ev, g), k)
    # C3: the record edited
    for what, f in (("one stored bit flipped", lambda r: r["windows"][0]["entries"].__setitem__(
                        5, (r["windows"][0]["entries"][5][0], r["windows"][0]["entries"][5][1] ^ 1 << 8))),
                    ("one change moved by one clock", lambda r: r["windows"][0]["entries"].__setitem__(
                        5, (r["windows"][0]["entries"][5][0] + 1, r["windows"][0]["entries"][5][1]))),
                    ("one change dropped", lambda r: r["windows"][0]["entries"].pop(5)),
                    ("output CRC changed", lambda r: r["windows"][0]["status"].__setitem__(
                        "crc_out", r["windows"][0]["status"]["crc_out"] ^ 1)),
                    ("input CRC changed", lambda r: r["windows"][0]["status"].__setitem__(
                        "crc_in", r["windows"][0]["status"]["crc_in"] ^ 1))):
        r = copy.deepcopy(good)
        f(r)
        row(f"record edited: {what}", judge_record(info, ev, r))
    # C4: the player program altered: one CHANGE one clock late (the board plays other inputs)
    prog = ba.read_prog(out, name)
    cands = [i for i, e in enumerate(prog) if i and e >> 34 == R.OP_CHANGE and (e >> 16 & R.DT_MAX) > 2]
    j = cands[len(cands) // 2]
    p2 = list(prog)
    p2[j] += 1 << 16
    if j + 1 < len(p2) and p2[j + 1] >> 34 in (R.OP_CHANGE, R.OP_BYTE) and (p2[j + 1] >> 16 & R.DT_MAX) > 1:
        p2[j + 1] -= 1 << 16
    r4 = sim_unit(out, name, exe, prog=p2)
    r4["prog_entries"] = len(prog)
    row(f"player program entry {j} played one clock late", judge_record(info, ev, r4))
    # C5: judged against another program's reference
    if os.path.exists(os.path.join(out, alt, "ref.json")):
        info5 = json.load(open(os.path.join(out, alt, "ref.json")))
        ref5 = ba.load_ref(out, alt)
        ev5 = R.events(ref5["in_t"], ref5["in_v"], ref5["out_t"], ref5["out_v"], ref5["T"])
        row(f"judged against {alt}'s reference", judge_record(info5, ev5, good))
    json.dump(rows, open(os.path.join(out, f"controls-{name}.json"), "w"), indent=1)
    for r in rows:
        print(f"{'ok ' if r['control_ok'] else 'BAD'} {r['verdict']:14s} {r['control']}: {r.get('first')}")
    return 0 if all(r["control_ok"] for r in rows) else 1


def divergence(out, name, units, res, rec, span=6):
    """First divergence (Dromajo-style): the clock, the pins, expected and
    actual values, the model's engines (PC, instruction) around it, and a
    window of both traces."""
    t = res["first_clock"]
    u = next((x for x in units if x.name == name), None)
    ref = _ba().load_ref(out, name)
    ev = R.events(ref["in_t"], ref["in_v"], ref["out_t"], ref["out_v"], ref["T"])
    got = [e for w in rec["windows"] for e in w["entries"]]
    k = res.get("first_index") or 0
    lo = max(0, k - 4)
    return dict(clock=t, what=res["first_difference"],
                model_changes=[[t_, f"{v:010x}"] for t_, v in ev[lo:k + 5]],
                board_changes=[[t_, f"{v:010x}"] for t_, v in got[lo:k + 5]],
                change_format="t, in16 << 24 | uo_out << 16 | uio_out << 8 | uio_oe (hex)",
                model_engines=_ba().divergence_context(u, t, span) if u else None)
