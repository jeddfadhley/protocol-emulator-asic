"""Self-check for the SWIM hand-in (not part of the judged path).

    python3 stranger/swim/check_swim.py [N_RANDOM_MSGS] [SEED]

Runs handin.py on the model exactly like stranger/kit/run_handin.py (same
r5common.run, same host-word rule), but with an STM8 SWIM target model on
pin 0 written from TASK.md ("The other side"), then decodes the recorded
line with an independent decoder and checks every limit in TASK.md.
"""
import asyncio
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import r5common                              # noqa: E402
from pemu.bench import ModelBench            # noqa: E402


class Target:
    """STM8 SWIM target, as TASK.md describes it (exact 8 MHz SWIM clock)."""

    def __init__(self):
        self.n = 0
        self.prev = 1
        self.state = "entry"
        self.rises = 0
        self.fall_t = None
        self.low_until = -1          # we pull low while n < low_until
        self.low_from = None
        self.sync_at = None
        self.bits = []
        self.frame_no = 0            # 0: command, 1: N, ...
        self.nbits = 3
        self.parity_fall = None
        self.ack_pending = False
        self.received = []           # (frame index, bits, ok)
        self.N = None
        self.errors = []

    def _driving(self):
        return self.low_from is not None and self.low_from <= self.n < self.low_until

    def step(self, wires):
        line = wires & 1
        n = self.n
        me = self._driving()
        if self.state == "entry":
            if self.prev == 1 and line == 0 and self.fall_t is None:
                self.fall_t = n
            if self.prev == 0 and line == 1 and self.fall_t is not None:
                self.rises += 1
                if self.rises == 9:          # end of first low + 8 pulses
                    self.sync_at = n + 500
                    self.low_from, self.low_until = n + 500, n + 1300
                    self.state = "sync"
        elif self.state == "sync":
            if n >= self.low_until:
                self.state = "frames"
        elif self.state == "frames" and not me:
            if self.prev == 1 and line == 0:            # host falling edge
                self.fall_t = n
            elif self.prev == 0 and line == 1 and self.fall_t is not None:
                low = n - self.fall_t
                if low > 64 * 6.25:
                    self.bits = []
                else:
                    self.bits.append(1 if low < 11 * 6.25 else 0)
                    if len(self.bits) == self.nbits + 2:     # start, data, parity
                        self._frame_done(n)
                self.fall_t = None if len(self.bits) else self.fall_t
        self.prev = line
        self.n += 1
        return 1 if self._driving() else 0

    def _frame_done(self, rise):
        b = self.bits
        # parity bit's falling edge: the last falling edge we saw
        pf = self.fall_t
        start_ok = b[0] == 0
        data = b[1:-1]
        par_ok = (sum(data) & 1) == b[-1]
        v = 0
        for x in data:
            v = v << 1 | x
        cmd_ok = True
        if self.frame_no == 0:
            cmd_ok = v == 0b010
        ok = start_ok and par_ok and cmd_ok
        self.received.append((self.frame_no, v, ok))
        if not ok:
            self.errors.append(f"target NACK frame {self.frame_no} bits {b}")
        t = max(pf + 138, rise + 12)
        self.low_from, self.low_until = t, t + (12 if ok else 125)
        self.state = "ack"
        self.bits = []
        if self.frame_no == 1:
            self.N = v
        self.frame_no += 1
        if self.frame_no >= 2 and self.frame_no == 5 + (self.N or 0):
            self.frame_no = 0
        self.nbits = 3 if self.frame_no == 0 else 8

    def tick_state(self):
        pass


class AckWatcher:
    """Moves Target from 'ack' back to 'frames' after its acknowledge."""

    def __init__(self, t):
        self.t = t

    def step(self, wires):
        t = self.t
        if t.state == "ack" and t.n >= t.low_until:
            t.state = "frames"
            t.fall_t = None


class Rec:
    def __init__(self):
        self.ch, self.last, self.n = [], None, 0

    def step(self, wires):
        v = wires & 1
        if v != self.last:
            self.ch.append((self.n, v))
            self.last = v
        self.n += 1


class H:
    MAX_CLOCKS = 50_000_000
    TAIL_CLOCKS = 1000

    @staticmethod
    def payload_bits(msg):
        return 24 + 8 * len(msg["data"])


def segments(ch, end):
    seg = []
    for i, (t, v) in enumerate(ch):
        t2 = ch[i + 1][0] if i + 1 < len(ch) else end
        seg.append((v, t, t2 - t))
    return seg


STATS = {}


def check(ch, end, msgs):
    """Independent decode of the line against TASK.md. Returns (problems, decoded msgs)."""
    P = []
    seg = segments(ch, end)
    i = 0
    if seg[0][0] != 1:
        P.append("line not idle high at start")
    i = 1
    v, t, L = seg[i]
    if v != 0 or L < 800:
        P.append(f"entry first low {L} < 800")
    i += 1
    for k in range(8):
        nom = 25000 if k < 4 else 12500
        for lev in (1, 0):
            v, t, L = seg[i]
            if v != lev or abs(L - nom) > nom * 0.05:
                P.append(f"entry pulse {k} level {lev}: {L} clocks (nominal {nom})")
            i += 1
    # release, then the target's sync (800 low)
    v, t, L = seg[i]
    i += 1
    v, t, L = seg[i]
    if v != 0 or L != 800:
        P.append(f"sync frame low {L}")
    sync_end = t + L
    i += 1
    out = []
    prev_ack_fall = None
    first = True
    frame_no, N = 0, None
    cur = None
    while i < len(seg) - 1:
        # gap (high) then a frame
        v, t, L = seg[i]
        assert v == 1
        start_fall = t + L
        if first:
            STATS["first gap"] = start_fall - sync_end
            if start_fall - sync_end < 12:
                P.append(f"first frame {start_fall - sync_end} clocks after sync")
            first = False
        else:
            STATS["min after ack"] = min(STATS.get("min after ack", 1 << 30), start_fall - prev_ack_fall)
        if not first and prev_ack_fall is not None and start_fall - prev_ack_fall < 131:
            P.append(f"frame {len(out)}: start {start_fall - prev_ack_fall} clocks after ack fall")
        i += 1
        nb = 3 if frame_no == 0 else 8
        bits = []
        for k in range(nb + 2):
            lv, lt, ll = seg[i]
            hv, ht, hl = seg[i + 1]
            bit = 1 if ll < 69 else 0
            bits.append(bit)
            STATS.setdefault("lows", set()).add(ll)
            if k != nb + 1:
                STATS.setdefault("highs", set()).add(hl)
            if bit and ll not in (12, 13):
                P.append(f"bit low {ll}")
            if not bit and not 119 <= ll <= 131:
                P.append(f"bit low {ll}")
            last = k == nb + 1
            if not last:
                if bit and not 119 <= hl <= 131:
                    P.append(f"bit high {hl}")
                if not bit and hl not in (12, 13):
                    P.append(f"bit high {hl} (frame {len(out)} bit {k})")
                i += 2
            else:
                if hv != 1:
                    P.append("parity bit has no high part")
                i += 2  # its high part is ended by the ack (not checked)
        # ack
        av, at, al = seg[i]
        if av != 0 or al != 12:
            P.append(f"ack low {al} (NACK or disturbed)")
        prev_ack_fall = at
        i += 1
        if bits[0] != 0:
            P.append("start bit not 0")
        data = bits[1:-1]
        if sum(data) & 1 != bits[-1]:
            P.append("bad parity")
        val = 0
        for x in data:
            val = val << 1 | x
        if frame_no == 0:
            if val != 2:
                P.append(f"command {val:03b}")
            cur = []
        else:
            cur.append(val)
        if frame_no == 1:
            N = val
        frame_no += 1
        if frame_no >= 2 and frame_no == 5 + N:
            out.append({"addr": cur[1] << 16 | cur[2] << 8 | cur[3], "data": cur[4:]})
            if cur[0] != len(cur[4:]):
                P.append("N mismatch")
            frame_no = 0
    if frame_no != 0:
        P.append("trace ends inside a command")
    if out != msgs:
        P.append(f"decoded {len(out)} messages, expected {len(msgs)}; mismatch")
    return P, out


def main():
    nrand = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    rng = random.Random(seed)
    msgs = [{"addr": 0x007F80, "data": [0xA0, 0x01]},
            {"addr": 0xFFFFFF, "data": [0xFF] * 3},
            {"addr": 0, "data": [0]},
            {"addr": 0x800000, "data": list(range(255))}]
    for _ in range(nrand):
        n = rng.choice([1, 2, rng.randint(1, 255)])
        msgs.append({"addr": rng.randint(0, 0xFFFFFF), "data": [rng.randint(0, 255) for _ in range(n)]})
    A = r5common.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    tgt = Target()
    b.gpio(tgt)
    b.monitor(AckWatcher(tgt))
    rec = b.monitor(Rec())
    problems, log = asyncio.run(r5common.run(b, H, A, msgs))
    for phase, used, limit in log:
        if limit is not None and used > limit:
            print(phase, used, limit)
    print(f"{len(msgs)} messages, {b.cycles} clocks, host rule:", "OK" if not problems else problems)
    print("target errors:", tgt.errors or "none")
    P, out = check(rec.ch, rec.n, msgs)
    print("decoder problems:", P[:20] or "none")
    print("decoded messages match:", out == msgs)
    print("stats:", STATS)
    return 0 if not (P or problems or tgt.errors) else 1


if __name__ == "__main__":
    sys.exit(main())
