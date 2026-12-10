"""pemu.audio_shield: the MAX98357A and SGTL5000 bench flows on the model."""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "board"))

from pemu import audio_shield as A  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402
from pemu.model import Core, is_port  # noqa: E402
from pemu.more.i2s import Dac  # noqa: E402


def test_sim_amp():
    r = asyncio.run(A.sim_amp(ModelBench()))
    assert abs(r["left_hz"] - 762.94) < 0.1 and abs(r["right_hz"] - 1525.88) < 0.1


def test_sim_shield_chip_id_init_tone_capture():
    r = asyncio.run(A.sim_shield(ModelBench()))
    assert r["chip_id"] >> 8 == 0xA0
    assert r["mclk_per_frame"] == [256]
    assert "register read-back: all equal" in r["log"]


def test_codec_model_rejects_wrong_mclk():
    """MCLK at CLKDIV 2 (8.33 MHz) is not 256 Fs: the model must say so."""
    b = ModelBench()
    codec = b.gpio(A.Sgtl5000())
    b.ui(A.DoutDriver(codec), A.DOUT - 8)
    orig = A.mclk_config
    A.mclk_config = lambda: A.EngineConfig(clkdiv=2, side_base=A.MCLK)
    try:
        asyncio.run(A.shield_start(b, A.Run(b), i2c_clkdiv=1, log=lambda s: None))
        asyncio.run(b.run(12 * A.FRAME_CLOCKS))
    finally:
        A.mclk_config = orig
    assert any("MCLK edges a frame" in p for p in codec.problems())


def test_codec_needs_mclk_before_i2c():
    b = ModelBench()
    b.gpio(A.Sgtl5000())

    async def go():
        await b.setup(A.E_CTL, A.program("i2c_master"), 0, A.i2c_config(1))
        await A.Run(b).start(1 << A.E_CTL)
        return await A.codec_read(b, A.CHIP_ID)
    with pytest.raises(IOError):
        asyncio.run(go())


def test_register_values_decode_as_intended():
    clk = dict((r, v) for r, v, _ in [s for s in A.INIT if s])
    c, i = clk[A.CHIP_CLK_CTRL], clk[A.CHIP_I2S_CTRL]
    assert (c >> 2) & 3 == 2 and c & 3 == 0 and (c >> 4) & 3 == 0      # 48 kHz, 256 Fs, no PLL
    assert i >> 8 & 1 == 1 and not i & 0x80 and (i >> 4) & 3 == 3 and i & 0xF == 0
    assert A.FRAME_CLOCKS == 1024 and A.MCLK_PERIOD * 256 == A.FRAME_CLOCKS


class _Link:
    """The bridge's transfer() on the model (as test_board_driver.ModelLink)."""

    def __init__(self):
        self.core = Core()

    def transfer(self, data):
        cmd, payload = data[0], data[1:]
        addr, rd = cmd & 0x7F, cmd & 0x80
        rx = bytearray(1)
        for k in range(0, len(payload), 2):
            if rd:
                self.core.clock(pre=True, addr=addr)
                w = self.core.clock(re=True, addr=addr)
                self.core.clock(rc=True, addr=addr)
                rx += bytes((w >> 8, w & 0xFF))
            else:
                self.core.clock(we=True, addr=addr, wdata=payload[k] << 8 | payload[k + 1])
            if not is_port(addr, self.core.bank, self.core.n):
                addr = (addr + 1) & 0x7F
        for _ in range(50):
            self.core.clock(ui_in=0xFF, uio_in=0xFF)
        return rx


def test_board_amp_path_through_the_driver():
    """`board amp` code path (pemu_board.Pemu register writes) on the model:
    the pins carry the tone ring as I2S."""
    import pemu_board
    link = _Link()
    chip = pemu_board.Pemu(link)
    b = A.chip_bench(chip)
    asyncio.run(A.amp_start(b, A.Run(b)))
    dac = Dac(A.BCLK, A.WS, A.DIN)
    core = link.core
    for _ in range(70 * A.FRAME_CLOCKS):
        out = core.pin_out & core.pin_oe & 0xFF | (~core.pin_oe & 0xFF)
        dac.step(out)
        core.clock(ui_in=0xFF, uio_in=out)
    w = A.tone_words()
    want = [(w[k], w[k + 1]) for k in range(0, len(w), 2)] * 3
    got = dac.frames()
    k = want.index(got[0])
    assert len(got) >= 60 and got == want[k:k + len(got)]
