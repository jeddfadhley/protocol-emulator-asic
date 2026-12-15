"""Witness folders (sw/pemu/witness.py): the committed board runs hold, and
broken copies fail. sigrok-cli is not needed here: captures are judged from
the recorded decodes (CI's witness job re-decodes them with sigrok-cli)."""

import glob
import os

import pytest

from pemu import sigrok_cli, witness

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
BOARD = sorted(glob.glob(os.path.join(ROOT, "test", "board", "*", "witness.json")))


@pytest.mark.parametrize("path", BOARD, ids=[os.path.basename(os.path.dirname(p)) for p in BOARD])
def test_committed_witness_holds(path):
    problems, _ = witness.check(os.path.dirname(path), decode=False)
    assert not problems, problems


def _toy(tmp_path):
    """A witness with a log limit and a capture limit (no decoder)."""
    w = witness.Witness(str(tmp_path / "2026-01-01-toy"), "toy", "a toy run",
                        {"date": "2026-01-01", "bitstream": {"sha256": "0" * 64}}, ["echo hi"])
    w.add_text("logs/run.log", "bits checked 1,000\nerrors 0\n")
    period = 100                                   # 1 MHz square wave, 10 ns samples
    samples = [((i // (period // 2)) % 2) << 7 for i in range(2000)]
    sigrok_cli.write_sr(w.path("captures/sq.sr"), samples, 100_000_000)
    w.limit("errors", 0, 0, "", "test", {"kind": "log_regex", "file": "logs/run.log",
                                          "regex": r"^errors (\d+)$"})
    w.limit("high time", 450, 550, "ns", "test", {"kind": "sr_pulses", "file": "captures/sq.sr",
                                                  "channel": "uio7", "level": 1})
    w.limit("bit rate", 1.9e6, 2.1e6, "bit/s", "test", {"kind": "sr_bitrate", "file": "captures/sq.sr",
                                                        "channel": "uio7", "nominal": 2e6})
    assert w.finish() == "PASS"
    return w.folder


def test_toy_witness_holds_and_every_control_fails(tmp_path):
    d = _toy(tmp_path)
    assert witness.check(d, decode=False) == ([], [])
    res = witness.controls(d, decode=False)
    assert len(res) == 4 and all(failed for _, failed, _ in res), res


def test_unlisted_file_and_private_path_fail(tmp_path):
    d = _toy(tmp_path)
    (tmp_path / "2026-01-01-toy" / "extra.txt").write_text("x")
    assert any("not listed" in p for p in witness.check(d, decode=False)[0])
    os.remove(os.path.join(d, "extra.txt"))
    with open(os.path.join(d, "logs", "run.log"), "a") as f:
        f.write("/Users/someone/x\n")
    witness.write_sums(d)
    assert any("private path" in p for p in witness.check(d, decode=False)[0])


def test_witness_is_never_overwritten(tmp_path):
    _toy(tmp_path)
    with pytest.raises(FileExistsError):
        witness.Witness(str(tmp_path / "2026-01-01-toy"), "t", "s", {})
