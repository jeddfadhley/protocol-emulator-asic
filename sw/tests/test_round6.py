"""sw/board/round6.py: the capture conversion and the model behind the bridge."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "board"))
import round6 as R  # noqa: E402


def test_raw_capture_round_trip_and_mapping(tmp_path):
    vals = np.array([0] * 100 + [1, 3, 2, 0, 8] * 20 + [0] * 100, dtype=np.uint8)
    p = tmp_path / "raw.sr"
    R.write_raw_sr(str(p), vals, 5e6)
    back, rate = R.read_raw_sr(str(p))
    assert rate == 5e6 and (back == vals).all()
    trace, first, n = R.judged_trace(back, [12, 3, None, 0], 5e6)
    assert first == 0 and n == len(np.flatnonzero(np.diff(vals.astype(int))))
    assert trace[100] == 1 << 12 and trace[101] == (1 << 12 | 1 << 3) and trace[104] == 1 << 0


def test_bridge_model_reads_what_was_written():
    ser = R.ModelSerial()
    link = R.SerialLink(ser=ser)
    chip = R.pemu_board.Pemu(link)
    chip.check()
    link.reset()
    chip.write(R.A_RAM_ADDR, 5)
    chip.write(R.A_RAM_DATA, 0x1234)
    chip.write(R.A_RAM_ADDR, 5)
    assert chip.read(R.A_RAM_DATA) == 0x1234
    # 1,000,000 Bd: a posted write is 6 bytes on the wire, 60 us of chip time
    t = ser.b.cycles
    chip.write(R.A_RAM_ADDR, 1)
    assert ser.b.cycles - t == 6 * R.UART_BYTE_CLOCKS + 1 == 3001   # + the write clock


def test_rle_model_counts_changes():
    vals = np.zeros(R.HALF, dtype=np.uint8)
    vals[1000:1010] = 1
    (n,) = R.rle_bytes_per_half(vals)
    assert 8 <= n < 8 + 2 * 2 + R.HALF // 640 + 2


def test_decoder_that_raises_is_a_fail():
    class Att:
        DECODER, CHANNELS, SAMPLERATE, ANNOTATION = "uart", {"rx": 0}, 1e6, "rx-data"
        OPTIONS = {"baudrate": "not a number"}
    res, got, bad = R.decode(Att, [0, 1] * 50, 1e6)
    assert res == [] and got == [] and bad and "decoder raised" in bad[0][2]
