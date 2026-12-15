"""stranger/draw.py: test 1's draw must still reproduce exactly, and test 2's
options (another round, an excluded list) must only remove names."""

import os
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
STRANGER = os.path.join(ROOT, "stranger")
sys.path.insert(0, STRANGER)
import draw  # noqa: E402

TEST1_RANDOMNESS = "56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87"
TEST1_DRAW = ["swim", "cec", "aud", "lfast", "seven_segment", "usb_power_delivery",
              "morse", "rc_encode", "sda2506", "microwire"]


def test_test1_draw_reproduces():
    assert draw.ROUND == 34613812
    assert len(draw.pool()) == 38
    assert draw.draw(TEST1_RANDOMNESS, draw.pool()) == TEST1_DRAW


def test_test1_cli_output_unchanged():
    out = subprocess.run([sys.executable, os.path.join(STRANGER, "draw.py"), TEST1_RANDOMNESS],
                         capture_output=True, text=True, check=True).stdout
    with open(os.path.join(STRANGER, "draw.txt")) as f:
        assert out == f.read()


def test_drawn1_is_test1_draw():
    assert draw.names_in(os.path.join(STRANGER, "drawn1.txt")) == TEST1_DRAW


def test_test2_round():
    # 2026-12-07 18:30:00 UTC on drand quicknet (genesis 1692803367, period 3 s)
    assert draw.ROUND2 == (1796668200 - 1692803367) // 3 + 1 == 34621612


def test_test2_pool():
    p = draw.pool(draw.names_in(os.path.join(STRANGER, "drawn1.txt")))
    assert len(p) == 28
    assert not set(p) & set(TEST1_DRAW)
    assert set(p) | set(TEST1_DRAW) == set(draw.pool())


def test_test2_cli_options():
    out = subprocess.run([sys.executable, os.path.join(STRANGER, "draw.py"), "--round", str(draw.ROUND2),
                          "--exclude-file", os.path.join(STRANGER, "drawn1.txt"), "ab" * 32],
                         capture_output=True, text=True, check=True).stdout.splitlines()
    assert out[0] == f"drand round {draw.ROUND2}: " + "ab" * 32
    names = [l.split(". ", 1)[1] for l in out[1:]]
    assert len(names) == 10 and len(set(names)) == 10
    assert not set(names) & set(TEST1_DRAW)


def test_unknown_exclusion_refused():
    try:
        draw.pool(["not_a_decoder"])
    except ValueError:
        return
    raise AssertionError("an excluded name outside the pool must be refused")


# ----- receive round (stranger/RECEIVE-PREREG.md): --count and --pool -----

def test_count_default_is_test1():
    assert draw.draw(TEST1_RANDOMNESS, draw.pool(), draw.COUNT) == TEST1_DRAW


def test_count_is_a_prefix_of_the_same_draw():
    # pick i depends only on the randomness, i and the names left, so a
    # shorter draw is the start of a longer one
    for n in (1, 5, 8, 10, 38):
        got = draw.draw(TEST1_RANDOMNESS, draw.pool(), n)
        assert len(got) == len(set(got)) == n
        assert got[:min(n, 10)] == TEST1_DRAW[:min(n, 10)]
    assert sorted(draw.draw(TEST1_RANDOMNESS, draw.pool(), 38)) == draw.pool()


def test_count_out_of_range():
    import pytest
    for n in (0, -1, 39):
        with pytest.raises(ValueError):
            draw.draw(TEST1_RANDOMNESS, draw.pool(), n)


def test_pool_file(tmp_path):
    f = tmp_path / "p.txt"
    f.write_text("# a pool\nzeta\nalpha  # first\n\nmid\n")
    assert draw.pool(path=f) == ["alpha", "mid", "zeta"]
    assert draw.pool(path=os.path.join(STRANGER, "pool.txt")) == draw.pool()
    f.write_text("a\nb\na\n")
    import pytest
    with pytest.raises(ValueError):
        draw.pool(path=f)


def test_receive_cli_options(tmp_path):
    base = [sys.executable, os.path.join(STRANGER, "draw.py"), "--round", "34700000"]
    out = subprocess.run(base + ["--pool", os.path.join(STRANGER, "pool.txt"), "--count", "8", "cd" * 32],
                         capture_output=True, text=True, check=True).stdout.splitlines()
    assert out[0] == "drand round 34700000: " + "cd" * 32
    names = [ln.split(". ")[1] for ln in out[1:]]
    assert names == draw.draw("cd" * 32, draw.pool(), 8) and len(names) == 8
    f = tmp_path / "p.txt"
    f.write_text("x\ny\nz\n")
    out = subprocess.run(base + ["--pool", str(f), "--count", "2", "cd" * 32],
                         capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(out) == 3 and {ln.split(". ")[1] for ln in out[1:]} < {"x", "y", "z"}


def test_receive_round_number():
    # RECEIVE-PREREG.md names the draw round with its time; the formula must hold
    import re
    path = os.path.join(STRANGER, "RECEIVE-PREREG.md")
    if not os.path.exists(path):      # branches cut before the receive round (stranger-human)
        import pytest
        pytest.skip("no RECEIVE-PREREG.md on this branch")
    text = open(path).read()
    m = re.search(r"draw: drand quicknet round \*\*(\d+)\*\*, published at \*\*(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) UTC\*\*", text)
    assert m, "RECEIVE-PREREG.md must name the draw round and its time"
    import calendar
    import time
    t = calendar.timegm(time.strptime(m.group(2), "%Y-%m-%d %H:%M:%S"))
    assert int(m.group(1)) == (t - 1692803367) // 3 + 1
