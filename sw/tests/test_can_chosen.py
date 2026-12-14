"""pemu.can_chosen: the declared list, the firmware's table and line formats,
and the --dry run on the model (a simulated retransmitting sender): GO when
every frame is acknowledged once; NO-GO when the sender misses one ACK and
resends (TEC 8, a repeated frame in Chronium's record)."""

import io
import json
import os
import re

from pemu import can_chosen as C

HERE = os.path.dirname(__file__)


def test_declared_list():
    f = C.declared()
    assert len(f) == C.N_FRAMES
    assert sorted({len(d) for _, d in f}) == list(range(9))
    assert len({i for i, _ in f}) == len(f) and {0x000, 0x7EF} <= {i for i, _ in f}
    assert all(0 <= i < 0x7F0 for i, _ in f)
    assert C.declared() == f                       # deterministic


def test_firmware_table_is_the_declared_list():
    with open(os.path.join(HERE, "..", "c2000_can_sender", "frames.h")) as fh:
        assert fh.read() == C.header(C.declared(), C.SEED)


def test_line_formats():
    f = C.declared()
    lines = [f"F {k} {i:03X} {len(d)} {d.hex().upper()}" for k, (i, d) in enumerate(f)]
    assert C.parse_list(lines) == f
    assert C.parse_list(lines[:3] + lines[4:]) is None             # a gap in k
    assert C.parse_done("done 24 tec_start=0 tec_max=0 tec_end=0 rec_end=0 abort=-1") == \
        {"sent": 24, "tec_start": 0, "tec_max": 0, "tec_end": 0, "rec_end": 0, "abort": -1}
    # the firmware prints exactly these fields
    with open(os.path.join(HERE, "..", "c2000_can_sender", "main.c")) as fh:
        src = fh.read()
    for key in ("done ", " tec_start=", " tec_max=", " tec_end=", " rec_end=", " abort="):
        assert f'"{key}"' in src


def _dry(tmp_path, *extra):
    out = io.StringIO()
    rc = C.main(["--dry", "--out", str(tmp_path / "w"), *extra], out=out)
    with open(tmp_path / "w" / "run.json") as fh:
        return rc, json.load(fh)["result"], out.getvalue()


def test_dry_go(tmp_path):
    """With the recessive edge of a 2.2 kOhm pull-up on ~300 pF (550 ns to 2.0 V)."""
    rc, r, text = _dry(tmp_path, "--dry-rise-ns", "550")
    assert rc == 0 and r["go"] and r["order_ok"] and r["peer_tec_max"] == 0
    assert re.search(r"^GO: CAN receive", text, re.M)


def test_dry_too_slow_bus_is_no_go(tmp_path):
    """A recessive edge later than Chronium's sample point (74 % of 2 us) breaks every frame."""
    rc, r, _ = _dry(tmp_path, "--dry-rise-ns", "1600")
    assert rc == 1 and r["peer_abort"] == 0 and r["decoded"] == 0


def test_dry_missed_ack_is_no_go(tmp_path):
    rc, r, _ = _dry(tmp_path, "--dry-miss-ack", "5")
    assert rc == 1 and not r["go"]
    assert r["peer_tec_max"] == 8 and r["repeated"] == 1 and r["extra"] == 1 and r["missing"] == 0
