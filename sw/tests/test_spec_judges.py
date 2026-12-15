"""pemu.spec_judges: the program list, the perturbations, the fast judges with
their negative controls, and the clock-ratio sweep. The full report (every
judge and control, about half an hour of model time) is
`python3 -m pemu.spec_judges --doc ../docs/spec-judges.md`."""

import os

import pytest

from pemu import spec_audit as sa
from pemu import spec_judges as J

DOC = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "spec-judges.md")


def test_pin_programs_are_the_48():
    assert len(J.PIN_PROGRAMS) == 48
    assert J.pin_programs_from_files() == J.PIN_PROGRAMS


def test_every_program_is_judged_or_has_a_reason():
    judged = {j.program for j in J.JUDGES}
    assert set(J.PIN_PROGRAMS) == judged | set(J.NA)
    assert all(len(why) > 20 for why in J.NA.values())
    # a program with a reason has no verified limit (sd_cmd: unverified only)
    for j in J.JUDGES:
        if j.program in J.NA:
            assert not any(J.verified(l) for l in j.limits), j.program


def test_every_counted_judge_has_a_control():
    for j in J.JUDGES:
        if j.shipped and j.program not in J.NA:
            assert j.control and j.control[0] is not None and j.control[1], (j.program, j.setting)
            assert all(p in {l.param for l in j.limits} for p in j.control[1]), (j.program, j.control[1])


def test_every_limit_names_a_document():
    for j in J.JUDGES:
        for l in j.limits:
            assert l.doc in J.DOCS and l.where, (j.program, l.param)


# ----- perturbations ------------------------------------------------------------------

def test_scale():
    s = [0, 0, 1, 1]
    assert J.p_scale(2)(s) == [0, 0, 0, 0, 1, 1, 1, 1]
    assert J.p_scale(0.5)(s) == [0, 1]


def test_move_and_align():
    s = [0, 0, 1, 1, 1, 1, 0, 0]
    assert J.p_move(0, True, 2)(s) == [0, 0, 0, 0, 1, 1, 0, 0]
    assert J.p_move(0, False, 1)(s) == [0, 0, 1, 1, 1, 1, 1, 0]
    # clk = bit 0 rises at 4; data = bit 1 changes at 2: moved to 4
    t = [(1 if i >= 4 else 0) | (1 if i >= 2 else 0) << 1 for i in range(8)]
    out = J.p_align(1, 0)(t)
    assert [(v >> 1) & 1 for v in out] == [0, 0, 0, 0, 1, 1, 1, 1]
    st, hd = sa.setup_hold(out, 0, 1)
    assert hd == [0]


def test_shift():
    assert J.p_shift(0, 2)([0, 1, 1, 0, 0, 0]) == [0, 0, 0, 1, 1, 0]


def test_force_and_break():
    assert J.p_force(0, 1, 0.5, 2)([0] * 8) == [0, 0, 0, 0, 1, 1, 0, 0]
    out = J.p_fill_longest(0, 1)([1] * 20)
    assert max(n for lv, st, n in sa.runs(out, 0) if lv == 1) < 20


# ----- fast judges and their controls ----------------------------------------------

FAST = ["mdio", "qspi_read", "spi_device", "can_rx", "can_rx_line", "smbus_pec", "pdm_mic"]


@pytest.mark.parametrize("name", FAST)
def test_fast_judge_within_and_control_fails(name):
    for j in J.JUDGES:
        if j.program != name:
            continue
        cfg, rows = J.run_judge(j)
        assert all(r.ok for r in rows), [(r.limit.param, r.worst) for r in rows if not r.ok]
        ok, text = J.run_control(j)
        assert ok, text


def test_irda_115200():
    j = next(j for j in J.JUDGES if j.program == "irda_tx" and j.setting == "115200 baud")
    cfg, rows = J.run_judge(j)
    got = {r.limit.param: r for r in rows}
    assert abs(got["signaling rate error"].worst - 0.469) < 0.01      # header: +0.47%
    assert abs(got["pulse duration"].worst - 1.62) < 1e-6             # header: 1.62 us
    assert J.run_control(j)[0]


def test_control_restores_the_recorder():
    j = next(j for j in J.JUDGES if j.program == "mdio")
    J.run_control(j)
    assert sa.Rec is not J._PRec and J._PERTURB is None


# ----- sweep --------------------------------------------------------------------------

def test_sweep_matches_the_audit():
    rows = {(r["programs"], r["clock"], r["rate"]): r for r in J.sweep()}
    u = rows[("uart_tx, uart_tx_min", 50e6, 115200)]
    assert u["clkdiv"] == 53 and abs(u["err"] - 0.469) < 0.01 and u["ok"]     # spec-audit.md
    c = rows[("can_tx", 66e6, 1e6)]
    assert not c["ok"] and abs(c["err"] + 12.0) < 0.01                        # the audit's KNOWN row
    i2c = {(r["mode"], r["clock"]): r for r in J.i2c_sweep()}
    assert not i2c[("Fast-mode", 66e6)]["ok"] and i2c[("Fast-mode", 50e6)]["ok"]   # KNOWN tLOW at 66 MHz


def test_doc_summary_adds_up():
    if not os.path.exists(DOC):
        pytest.skip("docs/spec-judges.md not generated")
    text = open(DOC).read()
    line = next(l for l in text.splitlines() if l.startswith("**Summary:"))
    import re
    n_within, total = map(int, re.search(r"(\d+) of (\d+) pin-driving", line).groups())
    n_out = int(re.search(r"; (\d+) violate", line).group(1))
    n_na = int(re.search(r"; (\d+) have no public", line).group(1))
    assert total == 48 and n_within + n_out + n_na == 48
