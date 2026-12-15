"""Human stranger round harness (stranger/human/): shortlist, draw, seed, rounds."""
import os
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
STRANGER = os.path.join(ROOT, "stranger")
sys.path.insert(0, STRANGER)
sys.path.insert(0, os.path.join(STRANGER, "human"))
import draw  # noqa: E402
import human  # noqa: E402
import judge  # noqa: E402


def test_shortlist():
    names = human.shortlist()
    assert names == ["caliper", "i2s", "pjdl", "st7735", "xy2-100"]
    for n in names:   # each has a sealed Round 5 hidden test and task sheet
        assert os.path.isfile(os.path.join(STRANGER, "r5", n, "hidden.py"))
        assert os.path.isfile(os.path.join(STRANGER, "r5", n, "TASK.md"))


def test_draw_one_from_shortlist():
    pool = draw.pool(path=os.path.join(STRANGER, "human-shortlist.txt"))
    picks = {draw.draw(f"{i:064x}", pool, count=1)[0] for i in range(200)}
    assert picks == set(pool)          # every name can be drawn
    out = subprocess.run([sys.executable, os.path.join(STRANGER, "draw.py"), "--round", "1",
                          "--pool", os.path.join(STRANGER, "human-shortlist.txt"), "--count", "1",
                          "ab" * 32], capture_output=True, text=True, check=True).stdout
    assert out.strip().splitlines()[-1] == " 1. " + draw.draw("ab" * 32, pool, count=1)[0]


def test_round_formula():
    # the receive round's draw: 2026-12-10 17:30:00 UTC = round 34706812 (RECEIVE-PREREG.md)
    assert human.drand_round("2026-12-10T17:30Z") == 34706812
    assert human.drand_round("2026-12-11T12:00Z") == 34729012   # Round 5's seed


def test_seed_words(tmp_path, monkeypatch):
    assert judge.beacon_for("uart-human-rehearsal") == "rehearsal"
    monkeypatch.setattr(judge, "BEACON_HUMAN_FILE", str(tmp_path / "none.txt"))
    assert judge.beacon_for("pjdl-human") == "dry-run"
    (tmp_path / "b.txt").write_text("ab" * 32 + "\n")
    monkeypatch.setattr(judge, "BEACON_HUMAN_FILE", str(tmp_path / "b.txt"))
    assert judge.beacon_for("pjdl-human") == "ab" * 32
