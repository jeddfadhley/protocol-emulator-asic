"""board-all regression guard: a block RAM that loses its parity bits.

The first board-all bitstream (openXC7 flow) read every ninth bit of the
player and recorder memories as 0, so all 20 units played on 15 Dec 2026
failed at clock 0 (test/board/2026-12-15-board-all-attempt1/). The
simulation could not see it: it ran the RTL, not the mapped RAM.

This test simulates the board variant with that fault modelled
(PEMU_REC_PARITY_DROP in fpga/basys3/pemu_basys3_rec.v):

  first layout (one memory per word, PEMU_REC_LANE=72) + fault
      -> the failure of attempt 1, reply for reply as the board gave it
  shipped layout (8-bit lanes) + fault
      -> PASS: no bit sits in a parity position

Needs Verilator; skipped without it.
"""

import gzip
import json
import os
import shutil

import pytest

from pemu import boardall as BA
from pemu import boardall_run as BR

ATTEMPT1 = os.path.join(BR.ROOT, "test", "board", "2026-12-15-board-all-attempt1", "units")
UNITS = ("s-check_id", "s-uart_rx", "s-edge_stamp")

pytestmark = pytest.mark.skipif(shutil.which("verilator") is None, reason="needs Verilator")


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    d = str(tmp_path_factory.mktemp("parity"))
    us = {u.name: u for u in BA.all_units(("shipped",))}
    for n in UNITS:
        assert BA.make_ref(us[n], d)["fits"]
    return d


def _run(out, tag, defines):
    exe = BR.build_sim(os.path.join(out, "_sim_" + tag), defines)
    res = {}
    for n in UNITS:
        rec = BR.sim_unit(out, n, exe)
        res[n] = (rec, BR.judge_unit(out, n, rec))
    return res


def test_first_layout_with_lost_parity_bits_is_attempt_1(out):
    res = _run(out, "old_drop", ("PEMU_REC_LANE=72", "PEMU_REC_PARITY_DROP"))
    for n in UNITS:
        rec, r = res[n]
        assert r["verdict"] == "FAIL" and r["first_clock"] == 0, (n, r)
        assert "uio_in fb (model ff)" in r["first_difference"], (n, r)
        st = rec["windows"][0]["status"]
        assert st["prog_err"] or st["underrun"], (n, st)
        # the board's own record of attempt 1: same flags, CRCs, counts and entries
        with gzip.open(os.path.join(ATTEMPT1, n, "board_record.json.gz"), "rt") as f:
            board = json.load(f)["windows"][0]
        assert st == board["status"], (n, st, board["status"])
        # (the simulation dumps the model's count of entries, the board what it stored)
        got = [list(e) for e in rec["windows"][0]["entries"]][:st["stored"]]
        assert got == board["entries"], n


def test_byte_lanes_pass_with_lost_parity_bits(out):
    res = _run(out, "new_drop", ("PEMU_REC_PARITY_DROP",))
    for n in UNITS:
        assert res[n][1]["verdict"] == "PASS", (n, res[n][1])


def test_first_layout_without_the_fault_passes(out):
    """The fault model, not the layout switch, is what breaks the first layout."""
    res = _run(out, "old", ("PEMU_REC_LANE=72",))
    for n in UNITS:
        assert res[n][1]["verdict"] == "PASS", (n, res[n][1])
