"""Round 6b: the Round 6 attempts with send() carried by the chip's packet RAM and DMA
(stranger/ROUND6B-PREREG.md).

    python3 sw/board/round6b.py rate                       # no board: words/s delivered, both ways
    python3 sw/board/round6b.py run --fake --yes --out D   # no board: the whole run on the model
    python3 sw/board/round6b.py check-link                 # board link only
    python3 sw/board/round6b.py preflight                  # no board: the pinned libirmp decodes
    python3 sw/board/round6b.py run --group G [--xiao P]   # board: the pre-registered run
    python3 sw/board/round6b.py run --plain NAME ...       # board: the control (old send(), not counted)
    python3 sw/board/round6b.py manifest
    python3 sw/board/round6b.py report [--judge judge.txt] [--run ID]

Round 6b is Round 7d (sw/board/round7.py, imported; through it round6.py)
with two declared changes, both on the host side of the SPI pins:

  1. send() by RAM and DMA. An attempt's scenario calls b.send(engine,
     words). Rounds 6 and 7 carried it as hostapi.HostApi.send does: one
     FIFO push per word, with a STATUS read whenever the host's count of the
     4-word FIFO reaches 4. Over USB a read takes 1 ms, so a program that
     empties its FIFO in under 1 ms ran out of data mid-frame. Here send()
     writes the words into the packet RAM (one burst), starts the engine's
     TX DMA channel (docs/isa.md section 3a) and returns when the channel's
     COUNT reads 0. The chip then feeds its own FIFO, one word per clock at
     most. stranger/<name>/ is unchanged; what changes is the bench under
     the scenario (Bench6b). A scenario that uses the packet RAM or a DMA
     channel itself, or sends to engine 2, gets the old send() from then on.

  2. Batched posted writes. pemu.fpga.SerialLink(batch=True) holds posted
     register writes and hands them to the USB port together, before the
     next read or wait. Same bytes, same order on the wire.

The bitstream, the lock RTL in it, the attempts, seeds, capture plan,
analyser, judges, rules, the 1 ms latency timer and the gate are Round 7d's.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import round6 as r6                                       # noqa: E402
import round7 as r7                                       # noqa: E402
from pemu import sigrok_cli                               # noqa: E402
from pemu.hostapi import HostApi                          # noqa: E402
from pemu.model import (A_DMA0, A_DMA0_ADDR, A_DMA0_COUNT, A_DMA1, A_DMA1_ADDR,  # noqa: E402
                        A_DMA1_COUNT, A_RAM_ADDR, A_RAM_DATA)

ROOT, STRANGER = r6.ROOT, r6.STRANGER
R6B = os.path.join(STRANGER, "round6b")                   # PREREG, the model run, the board output
SEND_BASE = 0                                             # packet RAM address send() loads from
SEND_CHUNK = 1023                                         # words per DMA run (COUNT is 11 bits, RAM 1,024)
BURST_WORDS = 32                                          # RAM words per SPI burst, as Chronium.ram_write
RAM_DMA_REGS = (A_RAM_ADDR, A_RAM_DATA, A_DMA0, A_DMA1, A_DMA0_ADDR, A_DMA0_COUNT,
                A_DMA1_ADDR, A_DMA1_COUNT)
FROZEN = ["sw/board/round6b.py", "sw/board/round6b_start.sh", "sw/board/round6b_judge.sh",
          "sw/board/round7.py", "sw/board/round6.py", ".github/workflows/round6b-judge.yaml",
          "stranger/round7/plan.json", "stranger/round7/attempts.txt",
          "stranger/judge.py", "sw/pemu/sigrok.py", "sw/pemu/sigrok_cli.py",
          "sw/pemu/witness.py", "sw/pemu/fpga.py", "sw/pemu/hostapi.py", "sw/pemu/host.py",
          "sw/board/pemu_board.py", "sw/ttboard/chronium.py"]

PlainBench = r6.BoardBench    # Rounds 6 and 7: send() word by word (hostapi.HostApi.send)
SENDS = []                    # one dict per bench made: how each send() was carried


class Bench6b(r6.BoardBench):
    """Round 6's BoardBench with send() carried by the packet RAM and the
    engine's TX DMA channel (change 1 above)."""

    def __init__(self, chip, link, deadline_s):
        super().__init__(chip, link, deadline_s)
        self.own_ram = False          # the scenario touched the RAM or a DMA channel itself
        self._in_send = False
        self.stats = {"sends_dma": 0, "sends_plain": 0, "words_dma": 0, "words_plain": 0,
                      "dma_polls": 0}
        SENDS.append(self.stats)

    async def write(self, addr, value):
        if addr in RAM_DMA_REGS and not self._in_send:
            self.own_ram = True
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        if addr == A_RAM_DATA and not self._in_send:
            self.own_ram = True
        return await super().read(addr, pop)

    async def send(self, engine, words, polls=100_000):
        words = [w & 0xFFFF for w in words]
        if engine not in (0, 1) or self.own_ram or not words:
            self.stats["sends_plain"] += 1
            self.stats["words_plain"] += len(words)
            return await HostApi.send(self, engine, words, polls)
        self.stats["sends_dma"] += 1
        self.stats["words_dma"] += len(words)
        self._in_send = True
        try:
            for i in range(0, len(words), SEND_CHUNK):
                part = words[i:i + SEND_CHUNK]
                await self.write(A_RAM_ADDR, SEND_BASE)
                for j in range(0, len(part), BURST_WORDS):
                    self._check()
                    burst = part[j:j + BURST_WORDS]
                    self.writes += len(burst)
                    self.chip.write(A_RAM_DATA, *burst)
                # DIR 0 (TX), then COUNT: the channel runs from the COUNT write
                await self.write(A_DMA0_ADDR + 2 * engine, SEND_BASE)
                await self.write(A_DMA0_COUNT + 2 * engine, len(part))
                for _ in range(polls):
                    self.stats["dma_polls"] += 1
                    if await self.read(A_DMA0_COUNT + 2 * engine, pop=False) & 0x7FF == 0:
                        break
                else:
                    raise TimeoutError("TX FIFO never drained")
        finally:
            self._in_send = False


class Board(r7.Board):
    """Round 7's Board with batched posted writes (change 2 above)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.link._batch = True
        self.link_info["posted_writes"] = "batched (SerialLink batch=True)"


def write_manifest(out):
    n = _r7_write_manifest(out)
    p = os.path.join(out, "manifest.json")
    m = json.load(open(p))
    m["kind"] = "round6b"
    with open(p, "w") as f:
        json.dump(m, f, indent=1)
    return n


def check_frozen():
    p = os.path.join(R6B, "PREREG")
    if not os.path.exists(p):
        raise SystemExit("stranger/round6b/PREREG missing: the pre-registration is not recorded")
    commit = open(p).read().split()[0]
    r = subprocess.run(["git", "diff", "--quiet", commit, "--"] + FROZEN, cwd=ROOT)
    if r.returncode:
        raise SystemExit(f"{FROZEN} differ from the pre-registration commit {commit}: refusing")
    for a, b in (("round6/plan.json", "round7/plan.json"), ("round6/attempts.txt", "round7/attempts.txt")):
        if open(os.path.join(STRANGER, a), "rb").read() != open(os.path.join(STRANGER, b), "rb").read():
            raise SystemExit(f"stranger/{b} differs from stranger/{a}: refusing")
    # the lock RTL: src/ must be the tree the pre-registration commit has
    if subprocess.run(["git", "diff", "--quiet", commit, "--", "src"], cwd=ROOT).returncode:
        raise SystemExit("src/ differs from the pre-registration commit: refusing")
    return commit


def board_one(name, bd, plan, out, k, capture=None):
    """round7.board_one, plus a line in <out>/sends.jsonl: how this try's
    send() calls were carried."""
    n0 = len(SENDS)
    rec = _r7_board_one(name, bd, plan, out, k, capture=capture)
    st = SENDS[n0] if len(SENDS) > n0 else {}
    with open(os.path.join(out, "sends.jsonl"), "a") as f:
        f.write(json.dumps({"name": name, "try": k, **st,
                            "host_writes": rec.get("host_writes"),
                            "host_reads": rec.get("host_reads"),
                            "scenario_s": rec.get("scenario_s")}) + "\n")
    return rec


def report(out, judge_txt=None, run_id=None):
    txt = _r7_report(out, judge_txt, run_id)
    return txt.replace("decode from the board's pins over a 1 ms host link. "
                       "Over the Mac's default 16 ms link, 19 of 37 did.",
                       "decode from the board's pins with send() carried by the chip's packet RAM "
                       "and DMA. With send() carried word by word over USB, 19 of 37 did in "
                       "Round 6 by one judge, and 21 in Round 7c and 27 in Round 7d by both.")


SINK = """.program sink
.wrap_target
    pull
.wrap
"""
SEND_CHECK_WORDS = 200


def send_check(bd):
    """Not an attempt: the new send() on this board (or the model). An
    engine that only pulls takes SEND_CHECK_WORDS words by RAM and DMA. OK
    when the channel's COUNT reaches 0, the FIFO ends empty and TX_OVERFLOW
    stays clear."""
    from pemu.asm import assemble
    from pemu.host import EngineConfig
    from pemu.model import R_STATUS, engine_base
    link, chip = bd.link, bd.chip
    link.reset()
    b = Bench6b(chip, link, 10.0)
    SENDS.pop()

    async def go():
        await b.setup(0, assemble(SINK), 0, EngineConfig(clkdiv=0))
        await b.start(1)
        t = link.clock()
        await b.send(0, list(range(1, SEND_CHECK_WORDS + 1)))
        return link.clock() - t, await b.read(engine_base(0) + R_STATUS, pop=False)
    try:
        took, st = r6.asyncio.run(go())
        err = None
    except TimeoutError as e:
        took, st, err = None, 0, repr(e)
    link.reset()
    ok = err is None and (st >> 5) & 7 == 0 and not st >> 14 & 1 and b.stats["sends_dma"] == 1
    return {"send_check_ok": ok, "send_check_words": SEND_CHECK_WORDS,
            "send_check_s": None if took is None else round(took, 5),
            "send_check_status": f"{st:#06x}", "send_check_polls": b.stats["dma_polls"],
            "send_check_error": err}


def link_measure(bd, *a):
    """round7.link_measure (posted writes now batched), plus send_check."""
    thr = _r7_link_measure(bd, *a)
    thr.update(send_check(bd))
    return thr


def gate(thr):
    """Round 7's gate (read round trip <= 2 ms) and the send check."""
    return _r7_gate(thr) and thr.get("send_check_ok", False)


# Round 7's runner, pointed at Round 6b (its code path is otherwise unchanged)
_r7_write_manifest, _r7_board_one, _r7_report = r7.write_manifest, r7.board_one, r7.report
_r7_link_measure, _r7_gate = r7.link_measure, r7.gate
r7.link_measure = link_measure
r7.gate = gate
r7.R7B = R6B
r7.FROZEN = FROZEN
r7.Board = Board
r7.write_manifest = write_manifest
r7.check_frozen = check_frozen
r7.board_one = board_one
r6.BoardBench = Bench6b


# ---------------------------------------------------------------- no board: the delivered rate

def rate(n_words=400, read_latency_s=r6.READ_LATENCY_S, bench=None):
    """On the model behind the bridge (ModelSerial, 1,000,000 Bd, reads
    read_latency_s): send n_words to an engine that takes a word every 3
    clocks. Returns the time from send()'s first byte to the last word
    entering the FIFO, and the longest wait between two words entering
    (a tap on the model's FIFO; the bench itself cannot see it)."""
    from pemu.asm import assemble
    from pemu.fpga import SerialLink
    from pemu.host import EngineConfig
    prog = assemble(SINK)
    ser = r6.ModelSerial(read_latency_s)
    link = SerialLink(ser=ser, batch=True)
    chip = r6.pemu_board.Pemu(link)
    chip.check()
    link.reset()
    b = (bench or Bench6b)(chip, link, 60.0)
    eng = ser.b.core.engines[0]
    pushes = []

    class Tap:                                  # every clock: a word entered engine 0's TX FIFO
        last = None

        def step(self, wires):
            head = eng.txf[-1] if eng.txf else None   # the words are 1, 2, 3, ...: all different
            if head is not None and head != self.last:
                pushes.append(ser.b.cycles)
                self.last = head
    ser.b.monitor(Tap())

    async def go():
        await b.setup(0, prog, 0, EngineConfig(clkdiv=0))
        await b.start(1)
        t0 = ser.b.cycles
        await b.send(0, list(range(1, n_words + 1)))
        return t0
    t0 = r6.asyncio.run(go())
    link._drain()
    r6._now(ser.b.run(2000))
    took = (pushes[-1] - t0) / r6.CLOCK if pushes else float("nan")
    gaps = [(b_ - a_) / r6.CLOCK for a_, b_ in zip(pushes, pushes[1:])]
    return {"words": n_words, "words_taken": len(pushes), "read_latency_ms": read_latency_s * 1e3,
            "send_s": round(took, 6), "words_per_s": round(len(pushes) / took, 1) if pushes else 0,
            "longest_gap_clocks": round(max(gaps) * r6.CLOCK) if gaps else None,
            "host_writes": b.writes, "host_reads": b.reads}


def cmd_rate(a):
    for n in (4, 20, 100, 400):
        for name, bench in (("RAM + DMA (Round 6b)", Bench6b), ("word by word (Rounds 6, 7)", PlainBench)):
            print(name, json.dumps(rate(n, bench=bench)), flush=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="round6b.py")
    ap.add_argument("cmd", choices=("run", "check-link", "preflight", "manifest", "report", "rate"))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--link", default=r7.FTDI_URL)
    ap.add_argument("--latency-timer", type=int, default=r7.LATENCY_TIMER_MS)
    ap.add_argument("--xiao")
    ap.add_argument("--group", type=int, action="append")
    ap.add_argument("--yes", action="store_true", help="no prompts (wiring already right)")
    ap.add_argument("--fake", action="store_true",
                    help="run: the board path on ModelSerial with a simulated capture (no hardware)")
    ap.add_argument("--plain", action="store_true",
                    help="run: the control. send() word by word, as Rounds 6 and 7 (not counted); "
                         "output in stranger/round6b/control/")
    ap.add_argument("--judge", help="report: sigrok_cli compare output")
    ap.add_argument("--run", help="report: the judge's run id")
    a = ap.parse_args(argv)
    if a.cmd != "run" and a.names:
        ap.error("attempt names only with run")
    if a.cmd == "run" and not a.fake and (a.link != r7.FTDI_URL or a.latency_timer != r7.LATENCY_TIMER_MS):
        ap.error("the pre-registered link is %s with latency timer %d ms"
                 % (r7.FTDI_URL, r7.LATENCY_TIMER_MS))
    if a.plain and (a.cmd != "run" or not a.names):
        ap.error("--plain is the control: run, with the attempt names")
    out = a.out or os.path.join(R6B, ("fake" if a.fake else "board") if not a.plain else
                                ("fake-control" if a.fake else "control"))
    if a.cmd == "rate":
        return cmd_rate(a)
    if a.cmd == "check-link":
        bd = Board(None, a.link, a.latency_timer)
        thr = link_measure(bd, 200, 50)
        print(json.dumps(thr, indent=1))
        bd.link.close()
        print(f"read round trip {thr['read_round_trip_ms']} ms, gate {r7.GATE_READ_MS} ms; send check "
              f"{'OK' if thr['send_check_ok'] else 'FAILED'}: {'OK' if gate(thr) else 'OUTSIDE THE GATE'}")
        return 0 if gate(thr) else 1
    if a.cmd == "preflight":
        return r7.cmd_preflight(a)
    if a.cmd == "manifest":
        print(write_manifest(out), "entries")
        return 0
    if a.cmd == "report":
        print(report(out, a.judge, a.run))
        return 0
    a.out = out
    os.makedirs(out, exist_ok=True)
    if a.plain:
        r6.BoardBench = PlainBench
    with open(os.path.join(out, "run.log"), "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "round6b " + (
            "CONTROL (send() word by word, not counted" if a.plain else "run (send() by RAM and DMA") +
            ", batched posted writes); the runner below is round7.py and its first line says round7d\n")
    return r7.cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
