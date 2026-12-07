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
