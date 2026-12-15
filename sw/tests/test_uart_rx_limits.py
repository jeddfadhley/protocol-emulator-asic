"""The two uart_rx limits in docs/uart-rx-limits.md, on the Python model (tests/uart_rx_limits.py)."""
import pytest

import uart_rx_limits as u


@pytest.mark.parametrize("e,sender,ok", [
    (+1.3, "ideal", True),     # back to back: below 80/79 - 1 = 1.27 %, rounded to the 0.1 % grid
    (+1.4, "ideal", False),    # back to back: the start wait re-arms at tick 79 and drifts
    (+1.9, "ideal", False),
    (+2.4, "ideal", False),
    (-4.6, "ideal", True),
    (+2.4, "gap0.4", True),    # 0.4 idle bits between frames restore the band
    (+4.3, "single", True),
    (+1.9, "pl011", True),     # the board harness's sender model adds an idle clock a frame
    (+2.4, "pl011", False),
])
def test_sender_rate(e, sender, ok):
    assert u.rate_passes(e, sender) is ok


def test_pl011_model_frames_are_slower_than_its_bits():
    assert u.pl011_frame_clocks(1.8) > 10 * u.CPB / 1.018 + 1


def test_six_glitches_give_the_extra_bytes():
    clean = u.glitch_run(1_562_500, 0, 2, 400)
    assert clean["go"] and clean["stray_bytes"] == 0 and clean["rx_overflow_blocks"] == 0
    r = u.glitch_run(1_562_500, 6, 2, 400)  # six 40 ns lows (80 ns: tests/uart_rx_limits.py glitches)
    assert r["byte_errors"] == 0 and r["framing_blocks"] == 0
    assert r["stray_bytes"] == 4 and r["rx_overflow_blocks"] == 1 and not r["go"]
