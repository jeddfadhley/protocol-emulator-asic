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
