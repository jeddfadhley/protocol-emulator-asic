"""`python3 -m pemu.lab`: every lab step in --sim, the scope-CSV measurements,
and the witness built from a simulated step.

Steps whose tool lives on another branch (audio-shield, xiao-i2c) run their
real sim when that worktree is next to this repo and PEMU_LAB_SLOW=1;
otherwise they must report BLOCKED (exit 3), and a stand-in tool checks the
command lines the runner composes.
"""

import json
import os
import subprocess
import sys
import textwrap

import pytest

from pemu import labsession as ls
from pemu import scopecsv, witness

SLOW = os.environ.get("PEMU_LAB_SLOW") == "1"


def lab(tmp_path, *argv):
    return ls.main(["--sim", "--quiet", "--session", str(tmp_path), "--date", "2026-12-10", *argv])


def log(tmp_path, step):
    return open(tmp_path / step / "log.txt").read()


def result(tmp_path, step):
    return json.load(open(tmp_path / step / "result.json"))["parts"]


# ------------------------------------------------------------------ scope CSV

def _square(period, t1, dt, duty=0.5, phase=0.0):
    edges, levels, t = [], [], phase
    while t < t1:
        edges += [t, t + duty * period]
        levels += [1, 0]
        t += period
    return scopecsv.square(edges, levels, 0, t1, dt)


def test_csv_layouts_and_frequency(tmp_path):
    t, v = _square(80e-9, 2e-6, 0.5e-9, duty=0.4)
    plain = tmp_path / "plain.csv"
    scopecsv.write(str(plain), t, [v])
    rigol = tmp_path / "rigol.csv"
    rigol.write_text("X,CH1,Start,Increment,\nSequence,Volt,0.0,5e-10,\n" +
                     "".join(f"{i},{x},\n" for i, x in enumerate(v)))
    tek = tmp_path / "tek.csv"
    head = ["Record Length,%d,,%s,%s" % (len(t), t[0], v[0]), "Sample Interval,5e-10,,%s,%s" % (t[1], v[1])]
    tek.write_text("\n".join(head + [f",,,{a},{b}" for a, b in zip(t[2:], v[2:])]) + "\n")
    for p in (plain, rigol, tek):
        f = scopecsv.measure(str(p), {"stat": "freq", "ch": 1})
        assert abs(f["min"] - 12.5e6) < 1e3, (p, f)
        d = scopecsv.measure(str(p), {"stat": "duty", "ch": 1})
        assert 39.5 < d["min"] <= d["max"] < 40.5, (p, d)


def test_csv_grid_delay_ring_sine(tmp_path):
    # edges on a 100 ns grid, one 3 ns off
    edges = [0, 100e-9, 300e-9, 403e-9, 500e-9]
    t, v = scopecsv.square(edges, [0, 1, 0, 1, 0], -50e-9, 600e-9, 0.25e-9)
    p = tmp_path / "g.csv"
    scopecsv.write(str(p), t, [v])
    g = scopecsv.measure(str(p), {"stat": "grid_resid_ns", "ch": 1, "nominal_ns": 100})
    assert g["n"] == 5 and abs(g["max"] - 3) < 0.1
    # delay: CH1 falls at 0, CH2 rises 73 ns later
    t1, a = scopecsv.square([0], [0], -10e-9, 90e-9, 0.1e-9)
    _, b = scopecsv.square([73e-9], [1], -10e-9, 90e-9, 0.1e-9)
    a = [3.3 if x < 0 else y for x, y in zip(t1, a)]
    scopecsv.write(str(p), t1, [a, b])
    d = scopecsv.measure(str(p), {"stat": "delay_ns", "ch": 1, "ch2": 2})
    assert d["n"] == 1 and abs(d["min"] - 73) < 0.2
    # ringing: one clean rise with a dip back through 1.65 V
    t2 = [i * 1e-9 for i in range(40)]
    v2 = [0] * 10 + [3.3, 3.3, 1.2, 3.3] + [3.3] * 26
    scopecsv.write(str(p), t2, [v2])
    assert scopecsv.measure(str(p), {"stat": "ring", "ch": 1})["max"] == 2
    # a 762.9 Hz sine on 1.65 V
    import math
    t3 = [i * 2e-6 for i in range(5000)]
    v3 = [1.65 + 0.4 * math.sin(2 * math.pi * 762.9 * x) for x in t3]
    scopecsv.write(str(p), t3, [v3])
    f = scopecsv.measure(str(p), {"stat": "sine_freq", "ch": 1})
    assert abs(f["min"] - 762.9) < 1
    assert abs(scopecsv.measure(str(p), {"stat": "mean_v", "ch": 1})["min"] - 1.65) < 0.02


# ------------------------------------------------------------------ native steps

def test_check_sim(tmp_path):
    assert lab(tmp_path, "check") == 0
    r = result(tmp_path, "check")["-"]
    assert r["verdict"] == "PASS"
    assert r["results"]["chip_id"] == 0x5045 and r["results"]["clock_hz"] == 50_000_000


def test_grid_sim_and_witness(tmp_path):
    assert lab(tmp_path, "grid") == 0
    r = result(tmp_path, "grid")
    assert r["uart"]["results"]["uart_model_offgrid_edges"] == 0
    assert r["uart"]["results"]["uart_bit_clocks"] == 432
    assert r["contrast"]["results"]["contrast_tone_flagged"] == 1
    assert (tmp_path / "grid" / "scope" / "lab-20261210-A1-uart-grid-persist.csv").exists()
    # the witness from the simulated step holds under tools/check_witness's check
    assert lab(tmp_path, "record", "grid", "a2_width_ns=0.4", "verdict=PASS") == 0
    assert lab(tmp_path, "witness", "grid") == 0
    w = tmp_path / "witness" / "2026-12-10-scope-grid"
    problems, _ = witness.check(str(w), decode=False)
    assert not problems, problems
    data = json.load(open(w / "witness.json"))
    assert data["verdict"] == "PASS"
    assert any(lm["measure"]["kind"] == "csv_scope" for lm in data["limits"])
    # a FAIL typed at the bench is recorded as a FAIL
    assert lab(tmp_path, "record", "grid", "verdict=FAIL") == 0
    assert lab(tmp_path, "witness", "grid", "--out", str(tmp_path / "w2")) == 0
    assert json.load(open(tmp_path / "w2" / "witness.json"))["verdict"] == "FAIL"
    assert not witness.check(str(tmp_path / "w2"), decode=False)[0]


@pytest.mark.parametrize("mode", ["none", "hammer", "imem"])
def test_reflex_sim(tmp_path, mode):
    assert lab(tmp_path, "reflex", mode) == 0
    r = result(tmp_path, "reflex")[mode]["results"]
    assert r[f"{mode}_clocks_after_sampling_edge"] == 3      # formal/lat_reflex.v
    if mode != "imem":
        assert r[f"{mode}_lat_min_clocks"] == r[f"{mode}_lat_max_clocks"]
    traffic = json.load(open(tmp_path / "reflex" / "traffic.json"))
    assert traffic[mode]["mode"] == mode


@pytest.mark.parametrize("step", ["ws2812", "uart"])
def test_boardcapture_steps_sim(tmp_path, step):
    assert lab(tmp_path, step) == 0
    assert lab(tmp_path, "witness", step) == 0
    w = json.load(open(tmp_path / "witness" / f"2026-12-10-scope-{step}" / "witness.json"))
    assert w["verdict"] == "PASS", [(lm["param"], lm["measured"]) for lm in w["limits"]]


def test_teensy_sim_prints_the_restore(tmp_path):
    assert lab(tmp_path, "teensy-wipe") == 0
    text = log(tmp_path, "teensy-wipe")
    assert "15 s" in text and "FLOAT CHECK" in text and "NO wires to the Basys" in text


@pytest.mark.skipif(not SLOW, reason="eth_pico sim takes minutes: PEMU_LAB_SLOW=1")
def test_eth_sim(tmp_path):
    assert lab(tmp_path, "eth", "ping") == 0


# ------------------------------------------------------------------ other branches' tools

@pytest.mark.parametrize("argv,module", [(["amp"], "audio_shield"), (["shield", "id"], "audio_shield"),
                                         (["synth"], "audio_shield"), (["clock"], "audio_shield"),
                                         (["i2c"], "i2c_xiao")])
def test_sibling_steps_sim(tmp_path, argv, module):
    if ls.sibling_sw(module) is not None and not SLOW:
        pytest.skip(f"pemu.{module} is here: its own sim takes minutes (PEMU_LAB_SLOW=1)")
    rc = lab(tmp_path, *argv)
    if ls.sibling_sw(module) is None:
        assert rc == 3 and "BLOCKED" in log(tmp_path, argv[0])
    elif SLOW:
        assert rc in (0, 3), log(tmp_path, argv[0])     # 3: a feature still being built


FAKE = '''
import sys
args = sys.argv[1:]
print("ARGS", " ".join(args))
if "--help" in args:
    if args[0] == "board":
        print("usage: board [--clkdiv CLKDIV] {amp,shield,capture,mclk,midi,stop}")
    else:
        print("usage: sim [--midi]")
    sys.exit(0)
if args[0] == "sim":
    print("GO   amp: ok")
    print("GO   shield: ok")
if args[:2] == ["board", "shield"]:
    print("CHIP_ID 0xA011 ACK")
if args[:2] == ["board", "capture"]:
    print("captured 256 frames: left 1000.2 Hz peak 8800, right 2500.0 Hz peak 4800")
'''


@pytest.fixture
def fake_audio(tmp_path, monkeypatch):
    sw = tmp_path / "fake_sw"
    (sw / "pemu").mkdir(parents=True)
    (sw / "pemu" / "__init__.py").write_text("")
    (sw / "pemu" / "audio_shield.py").write_text(textwrap.dedent(FAKE))
    monkeypatch.setenv("PEMU_AUDIO_SHIELD_SW", str(sw))
    ls._HELP.clear()
    monkeypatch.setattr(ls, "SW", str(tmp_path / "nowhere"))
    yield
    ls._HELP.clear()


def test_wrappers_compose_the_documented_commands(tmp_path, fake_audio):
    s = tmp_path / "board"
    base = ["--quiet", "--session", str(s), "--date", "2026-12-10", "--port", "/dev/X"]

    assert ls.main(base + ["amp"]) == 0
    assert "ARGS board amp --port /dev/X" in log(s, "amp")
    assert ls.main(base + ["shield", "mclk"]) == 0
    assert "ARGS board mclk --clkdiv 1 --port /dev/X" in log(s, "shield")
    assert ls.main(base + ["clock"]) == 0
    assert "ARGS board mclk --clkdiv 0" in log(s, "clock")
    assert ls.main(base + ["shield", "id"]) == 0
    assert result(s, "shield")["id"]["results"]["id_partid"] == 0xA0
    assert ls.main(base + ["shield", "rx"]) == 0
    assert result(s, "shield")["rx"]["results"]["rx_rx_left_hz"] == 1000.2
    assert ls.main(base + ["--seconds", "5", "synth"]) == 0
    assert "ARGS board midi --port /dev/X" in log(s, "synth")
    # sim: the tool's own sim
    assert lab(tmp_path / "sim", "amp") == 0
    assert lab(tmp_path / "sim", "synth") == 0
    assert "ARGS sim --midi" in log(tmp_path / "sim", "synth")


# ------------------------------------------------------------------ bookkeeping

def test_status_record_import(tmp_path, capsys):
    lab(tmp_path, "check")
    src = tmp_path / "stick"
    src.mkdir()
    (src / "lab-20261210-B1-reflex-none.png").write_bytes(b"png")
    (src / "lab-20261210-B1-reflex-none.csv").write_text("t,v\n0,0\n1,1\n")
    (src / "other.png").write_bytes(b"x")
    assert lab(tmp_path, "import", "reflex", str(src)) == 0
    have = sorted(os.listdir(tmp_path / "reflex" / "scope"))
    assert have == ["lab-20261210-B1-reflex-none.csv", "lab-20261210-B1-reflex-none.png"]
    assert lab(tmp_path, "record", "reflex", "none_min=71.5", "none_count=1200") == 0
    assert ls.readings(str(tmp_path), "reflex") == {"none_min": "71.5", "none_count": "1200"}
    capsys.readouterr()
    assert lab(tmp_path, "status") == 0
    out = capsys.readouterr().out
    assert "check" in out and "PASS" in out and "scope files missing: 4" in out


def test_every_step_has_a_card_and_a_body():
    assert list(ls.ORDER) == list(ls.STEPS)
    for key in ls.ORDER:
        text = "\n".join(ls.card_lines(key, None, "2026-12-10"))
        for word in ("PROBE", "SCOPE", "EXPECT", "PASS IF"):
            assert word in text, (key, word)
        assert key in ls.BODIES


def test_module_entry_point():
    p = subprocess.run([sys.executable, "-m", "pemu.lab", "card", "reflex"],
                       cwd=os.path.dirname(os.path.dirname(__file__)), capture_output=True, text=True)
    assert p.returncode == 0 and "JC3" in p.stdout and "JB2" in p.stdout
