"""Real-signal round tooling (stranger/realsig): tested on synthetic
recordings it makes itself, never on a sealed lab recording.

The ground-truth tests need sigrok-cli (SIGROK_CLI or PATH); they are
skipped without it. The model replay test runs a fixture receiver (the
receive round's example UART receiver on JC1) at every replay phase."""

import json
import os
import shutil
import sys

import numpy as np
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
RS = os.path.join(ROOT, "stranger", "realsig")
sys.path.insert(0, RS)
sys.path.insert(0, os.path.join(RS, "player"))
import devices  # noqa: E402
import groundtruth  # noqa: E402
import player_host  # noqa: E402
import replay  # noqa: E402
import srfile  # noqa: E402
import synth  # noqa: E402

CLI = groundtruth.find_cli()
needs_cli = pytest.mark.skipif(not CLI, reason="no sigrok-cli (set SIGROK_CLI)")


@pytest.fixture(scope="module")
def recs(tmp_path_factory):
    d = tmp_path_factory.mktemp("syn")
    out = {}
    for dev in devices.DEVICES:
        p = str(d / f"{dev}.sr")
        sig, msgs = synth.make(dev, p, seed=3)
        out[dev] = (p, sig, msgs)
    return out


def test_round_devices_are_the_lab_recordings():
    assert set(devices.ROUND_DEVICES) == {"can-bluepill", "ps2-usb-keyboard", "spi-pico-master",
                                          "onewire-ds18b20", "can-teensy", "ir-nec-remote"}
    for d in devices.DEVICES.values():
        for r in d["rates"]:
            assert devices.CHIP_CLOCK % r == 0 and player_host.SYSCLK % r == 0


def test_sr_round_trip_over_chunks(tmp_path):
    rng = np.random.default_rng(1)
    s = np.repeat(rng.integers(0, 8, 500), rng.integers(1, 40, 500))
    sig = srfile.Signal.from_samples(1_000_000, s, ["D2", "D3", "D4"])
    p = str(tmp_path / "x.sr")
    srfile.write_sr(p, sig, chunk_samples=777)
    back = srfile.read_sr(p, ["D2", "D3", "D4"])
    assert back.rate == sig.rate and back.n == sig.n
    assert np.array_equal(back.samples(), s)
    one = srfile.read_sr(p, ["D3"])
    assert np.array_equal(one.samples(), (s >> 1) & 1)


def test_gap_rule_touches_only_long_idle():
    sig = srfile.Signal(1_000_000, 100, ["a"], [0, 10, 60, 62], [1, 0, 1, 0])
    cs, cuts = replay.compress_gaps(sig, 20)
    assert cuts == [(10, 50, 20), (62, 38, 20)]
    assert cs.lengths().tolist() == [10, 20, 2, 20]


def test_sample_and_hold_rule_exact():
    sig = srfile.Signal(5_000_000, 7, ["a"], [0, 1, 3], [0, 1, 0])
    for q in range(4):
        tr = replay.TickRuns(sig, q)
        # tick k shows sample floor(k / 10 + q / 4)
        per_tick = [int(np.floor(k / 10 + q / 4)) for k in range(tr.n)]
        want = [sig.samples()[s] << devices.PIN_BITS[0] for s in per_tick]
        assert list(tr.samples()) == want
        assert replay.edge_check(sig, tr)["ok"]


def test_edge_check_catches_a_moved_edge():
    sig = srfile.Signal(1_000_000, 100, ["a"], [0, 10, 30], [0, 1, 0])
    tr = replay.TickRuns(sig, 0)
    tr.starts[1] += 1
    assert not replay.edge_check(sig, tr)["ok"]


def test_run_samples_random_access():
    rs = replay.RunSamples([0, 5, 9], [1, 2, 3], 12)
    assert [rs[i] for i in range(12)] == [1] * 5 + [2] * 4 + [3] * 3
    assert [rs[i] for i in (11, 0, 7, 3)] == [3, 1, 2, 1]
    with pytest.raises(IndexError):
        rs[12]


@needs_cli
@pytest.mark.parametrize("dev", sorted(devices.DEVICES))
def test_ground_truth_equals_generator(recs, dev):
    p, sig, msgs = recs[dev]
    gt = groundtruth.ground_truth(p, dev, cli=CLI)
    assert gt["valid"], gt["problems"] + gt["checks"]
    assert gt["messages"] == msgs


@needs_cli
def test_ground_truth_rejects_a_broken_frame(tmp_path, recs):
    p, sig, msgs = recs["can-teensy"]
    s = sig.samples().copy()
    e = int(sig.edges(0)[40])
    s[e:e + 10] ^= 1                          # one bit time flipped on the bus line only
    bad = str(tmp_path / "bad.sr")
    srfile.write_sr(bad, srfile.Signal.from_samples(sig.rate, s, sig.names))
    shutil.copy(os.path.splitext(p)[0] + ".json", os.path.splitext(bad)[0] + ".json")
    gt = groundtruth.ground_truth(bad, "can-teensy", cli=CLI)
    assert not gt["valid"]


@needs_cli
def test_device_record_checks(recs):
    p, sig, msgs = recs["ir-nec-remote"]
    frames = [m for m in msgs if not m.get("repeat")]
    names = [f"b{m['command']}" for m in frames]
    assert groundtruth.ground_truth(p, "ir-nec-remote", {"presses": names}, CLI)["valid"]
    assert not groundtruth.ground_truth(p, "ir-nec-remote", {"presses": names[:-1]}, CLI)["valid"]
    p, sig, msgs = recs["spi-pico-master"]
    assert groundtruth.ground_truth(p, "spi-pico-master", {"pattern": "pico-examples-spi_master"}, CLI)["valid"]


def test_model_replay_end_to_end(recs):
    p, sig, msgs = recs["uart-synthetic"]
    rx = replay.rx_signal(p, "uart-synthetic")
    handin = os.path.join(RS, "testdata", "uart_handin.py")
    for q in (0, 3):
        r = replay.run_handin(rx, "uart-synthetic", handin, q, msgs)
        assert r["verdict"] == "PASS", r["problems"]
        assert r["observed_check"]["ok"] and r["edge_check"]["ok"]
    wrong = msgs[:-1] + [msgs[-1] ^ 1]
    assert replay.run_handin(rx, "uart-synthetic", handin, 0, wrong)["verdict"] == "FAIL"


@pytest.mark.parametrize("dev", sorted(devices.DEVICES))
def test_player_encoding_is_exact(recs, dev):
    p, sig, msgs = recs[dev]
    plan = player_host.plan(p, dev)
    assert plan["ok"]


def test_player_splits_long_runs_exactly():
    sig = srfile.Signal(500_000, 40_000_000, ["a"], [0, 3, 39_999_000], [1, 0, 1])
    w = player_host.encode(sig, 1)
    assert len(w) > 3 and player_host.verify(sig, w, 1)


def test_player_chunks_end_in_idle_gaps(recs):
    p, sig, msgs = recs["ir-nec-remote"]
    plan = player_host.plan(p, "ir-nec-remote", max_words=200)
    g = devices.gap_samples("ir-nec-remote", plan["signal"].rate)
    L = plan["signal"].lengths()
    assert len(plan["chunks"]) > 1
    for a, b in plan["chunks"][:-1]:
        assert L[b - 1] >= g
    with pytest.raises(ValueError):
        player_host.plan(recs["spi-pico-master"][0], "spi-pico-master", max_words=50)


def test_witness_compare(tmp_path, recs):
    """A witness that saw the plan at 5 MHz with 80 ppm of clock error and a
    reload that lengthened one idle gap passes; one with a lost edge fails."""
    p, sig, msgs = recs["ir-nec-remote"]
    plan = player_host.plan(p, "ir-nec-remote", max_words=200)
    cs = plan["signal"]
    a, b = plan["chunks"][1]
    t = cs.starts / cs.rate * (1 + 80e-6)
    t[b:] += 0.25                              # the reload after chunk 1
    rate = 5_000_000
    k = np.ceil(t * rate).astype(np.int64)
    n = int(k[-1]) + rate // 100
    wsig = srfile.Signal(rate, n, ["D2"], k, cs.values)
    good = str(tmp_path / "w.sr")
    srfile.write_sr(good, wsig)
    assert all(ok for _, ok, _ in player_host.witness_compare(good, p, "ir-nec-remote"))
    lost = srfile.Signal(rate, n, ["D2"], np.delete(k, [5, 6]), np.delete(cs.values, [5, 6]))
    bad = str(tmp_path / "wb.sr")
    srfile.write_sr(bad, lost)
    assert not all(ok for _, ok, _ in player_host.witness_compare(bad, p, "ir-nec-remote"))
