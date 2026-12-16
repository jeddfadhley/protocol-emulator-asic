"""pemu.certify without the solver: which programs it certifies, the job it
derives, and the cases it must refuse (formal/certify/RULES-2026-12-16.md).
The solver runs are formal: .github/workflows/certify.yaml."""
import os

import pytest

from pemu import certify as C
from pemu import timing as T

ROOT = C.ROOT
CONTROLS = os.path.join(ROOT, "formal", "certify", "controls")
THE_17 = ("dac dshot i2s irda_tx irda_tx_min pdm_mic prbs_tx reflex sd_cmd spi_fast spi_master uart_tx "
          "uart_tx_min vga_pixels vga_plasma vga_sync ws2812").split()


def derive(rel, cfg=None):
    path = os.path.join(ROOT, rel)
    prog = T.load_shipped(path)
    return C.derive(prog, cfg or C.configs(path, prog)[0])


def test_every_shipped_pass_is_listed():
    acc, tally = C.accepted_list()
    files = {f for f, *_ in acc}
    for name in THE_17:
        assert f"sw/programs/{name}.pasm" in files
    shipped = {f for f in files if f.startswith("sw/programs/") and f.count("/") == 2}
    assert shipped == {f"sw/programs/{n}.pasm" for n in THE_17}
    assert tally["accepted"] == len(acc) and tally["configs"] == tally["no_pins"] + tally["flagged"] + len(acc)


def test_uart_tx_job():
    job, info = derive("sw/programs/uart_tx.pasm")
    (e, _, kw, data), = job["engines"]
    assert kw["x"] == 7 and kw["out_base"] == 0 and kw["in_base"] == 8
    assert info["env_pins"] == [] and info["per_chip"] == []
    assert set(data) == {"y", "crc"} and info["equal_free"] == ["y", "crc", "crcpoly"]
    assert job["data_out"]


def test_reflex_waits_on_an_input_only_pin():
    job, info = derive("sw/programs/reflex.pasm")
    assert info["env_pins"] == [8] and 8 not in info["written_pins"]


@pytest.mark.parametrize("name", ["feedback_const", "mac_clean"])
def test_refused_although_the_tool_accepts(name, tmp_path):
    path = os.path.join(CONTROLS, name + ".pasm")
    prog = T.load_shipped(path)
    cfg = T.shipped_cfgs(prog.name)[0]
    assert C.accepted(prog, cfg)[0]
    with pytest.raises(C.Refused):
        C.derive(prog, cfg)
    r = C.certify(path, cfg, out=str(tmp_path))
    assert r["verdict"] == "REFUSED" and not r["certified"]


def test_feedback_refused_even_when_forced(tmp_path):
    path = os.path.join(CONTROLS, "feedback_data.pasm")
    prog = T.load_shipped(path)
    cfg = T.shipped_cfgs(prog.name)[0]
    assert not C.accepted(prog, cfg)[0]
    with pytest.raises(C.Refused, match="pin feedback"):
        C.derive(prog, cfg)
    assert C.certify(path, cfg, out=str(tmp_path))["verdict"] == "NOT ACCEPTED"


def test_per_chip_data_option():
    job, info = derive("sw/programs/uart_tx.pasm")
    job2, info2 = C.derive(T.load_shipped(os.path.join(ROOT, "sw/programs/uart_tx.pasm")),
                           T.shipped_cfgs("uart_tx")[0], per_chip=("y",))
    assert info2["per_chip"] == ["y"] and "y" not in info2["equal_free"]


def test_harness_patch_keeps_assertion_lines():
    path = os.path.join(ROOT, "sw/programs/uart_tx.pasm")
    prog = T.load_shipped(path)
    cfg = T.shipped_cfgs("uart_tx")[0]
    job, info = C.derive(prog, cfg)
    ctx = C._Ctx("t_uart_tx", prog, job, cfg, info)
    plain, meta0 = ctx.gen2.build("t_uart_tx")
    text, meta = C.equal_free_patch(plain, dict(meta0, script=[list(s) for s in meta0["script"]]), ctx.unset)
    lines = text.split("\n")
    for n, name in meta["assert_lines"].items():
        assert lines[int(n) - 1].rstrip().endswith("// " + name)
    assumes = [ln for ln in lines if "assume (d_a == d_b)" in ln]
    assert len(assumes) == 3 and any("e0.crcpoly" in ln for ln in assumes)
    assert "e0.crcpoly" in text and text.count("1'b1, 7'h") == 3


@pytest.mark.parametrize("name", ["in_feedback", "in_branch"])
def test_in_source_controls_never_certified(name, tmp_path):
    # the `in` source bug (21ffbbb6): the fixed tool rejects both, so certify reports NOT ACCEPTED
    path = os.path.join(CONTROLS, name + ".pasm")
    prog = T.load_shipped(path)
    cfg = T.shipped_cfgs(prog.name)[0]
    assert not C.accepted(prog, cfg)[0]
    r = C.certify(path, cfg, out=str(tmp_path))
    assert r["verdict"] == "NOT ACCEPTED" and not r["certified"]
    if name == "in_feedback":
        with pytest.raises(C.Refused, match="pin feedback"):
            C.derive(prog, cfg, force=True)
