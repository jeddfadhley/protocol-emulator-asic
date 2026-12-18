"""board-all harness: the Python chip, the player program format, the judge."""

import asyncio
import random

from pemu import recplay as R
from pemu.model import A_ID, CHIP_ID
from pemu.pinbench import PinBench


def test_pinbench_reads_the_id_over_spi():
    b = PinBench()
    assert asyncio.run(b.read(A_ID)) == CHIP_ID
    assert b.cycles == 204          # 3 bytes at SCK = clk / 8, as RtlBench


def test_scenario_runs_and_program_plays_back():
    from pemu.scenarios import SCENARIOS
    fn = next(s for s in SCENARIOS if s.__name__ == "uart_tx")
    b = PinBench()
    asyncio.run(fn(b))
    prog = R.encode(b.in_t, b.in_v)
    assert R.check_program(prog, b.in_t, b.in_v) == len(b.in_t)
    assert len(prog) < len(b.in_t) // 5     # SPI bytes and repeats compress


def test_random_inputs_round_trip():
    rng = random.Random(3)
    t, ts, vs = 0, [], []
    v = R.RESET_IN16
    for _ in range(3000):
        t += rng.choice([1, 2, 3, 4, 8, 300, 1 << 19])
        v ^= 1 << rng.randrange(16)
        ts.append(t if ts else 0)
        vs.append(v)
    prog = R.encode(ts, vs)
    R.check_program(prog, ts, vs)


def test_judge_catches_one_bit():
    from pemu.boardall_run import judge_record
    ev = [(0, 0x10FF000000), (10, 0x10FF010000), (25, 0x10FF000000)]
    info = dict(clocks=40, crc_in="00000000", crc_out="00000000")
    st = dict(state=4, underrun=0, prog_err=0, clocks=40, crc_in=0, crc_out=0, events=3)
    rec = dict(loaded=5, prog_entries=5, windows=[dict(window=0, status=st, entries=list(ev))])
    assert judge_record(info, ev, rec)["verdict"] == "PASS"
    bad = dict(rec, windows=[dict(window=0, status=st, entries=[ev[0], (10, ev[1][1] ^ 1), ev[2]])])
    r = judge_record(info, ev, bad)
    assert r["verdict"] == "FAIL" and r["first_clock"] == 10


class _FakeBoard:
    """Answers the recorder protocol from the model, as a correct board would:
    tests the board driver's sequencing (load, clear, windows, dumps)."""

    def __init__(self, ev, info, depth):
        self.ev, self.info, self.depth = ev, info, depth
        self.loaded, self.skip, self.s = 0, 0, self

    def write(self, data):
        i = 0
        while i < len(data):
            c = chr(data[i])
            if c == "w":
                self.loaded += 1
                i += 10
            elif c == "j":
                self.skip = int(data[i + 1:i + 9], 16)
                i += 9
            else:
                i += {"n": 9, "m": 11, "r": 5}[c]

    def x(self, data, n):
        from pemu import recplay as R
        c = chr(data[0])
        if c == "S":
            return bytes(n)
        if c in "zg":
            self.loaded = 0 if c == "z" else self.loaded
            return b"k"
        if c == "v":
            return b"vrec1k"
        if c == "q":
            i = self.info
            fields = dict(state=4, flags=0, loaded=self.loaded, events=len(self.ev),
                          stored=min(self.depth, max(0, len(self.ev) - self.skip)),
                          crc_in=int(i["crc_in"], 16), crc_out=int(i["crc_out"], 16), clocks=i["clocks"])
            return ("q" + "".join(f"{fields[k]:0{d}x}" for k, d in R.STATUS_FIELDS) + "k").encode()
        if c == "d":
            v = int(data[1:9], 16)
            a, k = v >> 16, v & 0xFFFF
            win = self.ev[self.skip:self.skip + self.depth][a:a + k]
            return ("d" + "".join(f"{t << 40 | s:018x}" for t, s in win) + "k").encode()
        raise AssertionError(data[:20])

    def status(self):
        from pemu import recplay as R
        return R.parse_status(self.x(b"q", R.STATUS_LEN + 2))


def test_board_driver_against_a_fake_board(tmp_path, monkeypatch):
    import json
    from pemu import boardall as ba, boardall_run as br
    u = next(x for x in ba.shipped_units() if x.name == "s-uart_tx")
    ba.make_ref(u, str(tmp_path))
    info = json.load(open(tmp_path / u.name / "ref.json"))
    ref = ba.load_ref(str(tmp_path), u.name)
    ev = R.events(ref["in_t"], ref["in_v"], ref["out_t"], ref["out_v"], ref["T"])
    monkeypatch.setattr(ba, "RECORDER_DEPTH", 16)       # force several windows
    fake = _FakeBoard(ev, info, 16)
    rec = br.board_unit(str(tmp_path), u.name, fake)
    assert len(rec["windows"]) == -(-len(ev) // 16) > 2
    res = br.judge_record(info, ev, rec)
    assert res["verdict"] == "PASS", res["problems"]
    fake.ev = ev[:30] + [(ev[30][0], ev[30][1] ^ 1 << 16)] + ev[31:]
    assert br.judge_record(info, ev, br.board_unit(str(tmp_path), u.name, fake))["verdict"] == "FAIL"
