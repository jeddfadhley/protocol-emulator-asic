"""The receive round's kit (stranger/receive/, RECEIVE-PREREG.md): the
playback device, the host rule, the judge's verdicts on the example and on
hand-ins that must fail (the judge's negative controls)."""
import asyncio
import os
import random
import subprocess
import sys
import types

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
STRANGER = os.path.join(ROOT, "stranger")
sys.path.insert(0, os.path.join(STRANGER, "receive"))
import rxcommon as rx  # noqa: E402

from pemu import model as M  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402

H = rx.load(os.path.join(STRANGER, "rx", "example_uart_rx", "hidden.py"), "t_hidden")
GOOD = rx.load(os.path.join(STRANGER, "example_uart_rx-rx", "handin.py"), "t_handin")


def judge(A, seed="t", corner=None):
    """(passed, report, reason) of hand-in A on the example's hidden test."""
    b = ModelBench()
    try:
        asyncio.run(rx.scenario(b, random.Random(seed), H, A, corner))
        return True, rx.scenario.last, ""
    except AssertionError as e:
        return False, rx.scenario.last, str(e)


def variant(**over):
    """The good hand-in with setup() or receive() replaced."""
    return types.SimpleNamespace(**{"setup": GOOD.setup, "receive": GOOD.receive, **over})


def test_playback_drives_ui_and_uio_one_sample_per_clock():
    b = ModelBench()
    sig = [1 << 16 | 0x01] * 5 + [0x02] * 5 + [1 << 23 | 0x03] * 5
    pb = rx.Playback(sig, 1 << 16 | 1 << 23 | 0x03).attach(b)
    seen = []
    b.monitor(types.SimpleNamespace(step=lambda w: seen.append((w & 3) | (b.ui_drive & 0x81) << 16)))
    asyncio.run(b.run(4))                  # not started: holds the first value
    assert not pb.started and set(seen[1:]) == {sig[0]}
    pb.start(lead=3)
    asyncio.run(b.run(3 + len(sig) + 5))
    assert pb.done and pb.disturbed == 0
    k = seen.index(0x02)                   # the first changed sample
    assert seen[k - 5:k + 10] == sig[:15][0:5] + sig[5:15]
    assert seen[-1] == sig[-1]             # holds the last value


def test_playback_idle_low_lines_show_no_pulse_at_clock_0():
    b = ModelBench()
    sig = [0] * 20 + [1 << 16 | 0x01] * 5 + [0] * 5
    pb = rx.Playback(sig, 1 << 16 | 0x01).attach(b)
    seen = []
    b.monitor(types.SimpleNamespace(step=lambda w: seen.append((w & 1) | (b.ui_drive & 1) << 16)))
    asyncio.run(b.run(10))
    pb.start(lead=0)
    asyncio.run(b.run(40))
    assert seen[:25] == [0] * 25 and seen.count(1 << 16 | 1) == 5 and pb.disturbed == 0


def test_playback_refuses_host_pins_and_outputs():
    for bit in (20, 21, 22, 8, 14):        # ui_in[4..6] are the host's SPI pins; 8-14 are outputs
        with pytest.raises(ValueError):
            rx.Playback([0, 0], 1 << bit)


def test_example_passes_with_random_timing_and_at_each_corner():
    for seed in ("a", "b", "c"):
        ok, rep, why = judge(GOOD, seed)
        assert ok and rep["matched"] == rep["messages"] == 12, why
        assert rep["reads"] <= rep["read_limit"] == 4 * 12 * 5 + 64
    for corner in H.CORNERS:
        ok, rep, why = judge(GOOD, "a", corner)
        assert ok, (corner, why)


def test_timing_generator_does_not_change_the_messages():
    msgs = H.messages(random.Random("m"))
    r1, r2 = random.Random("m"), random.Random("m")
    H.messages(r1), H.messages(r2)
    s1, _ = rx.make_stimulus(H, msgs, r1)
    s2, _ = rx.make_stimulus(H, msgs, r2, "fast")
    assert s1 != s2 and r1.random() == r2.random()


# ----- hand-ins the judge must fail -----

def test_control_returns_nothing():
    async def receive(bench, info):
        await bench.run(info["clocks"])
        return []
    ok, rep, why = judge(variant(receive=receive))
    assert not ok and rep["matched"] == 0 and "0 of 12" in why


def test_control_one_message_wrong_missing_or_extra():
    for change in (lambda m: m[:5] + [m[5] ^ 1] + m[6:], lambda m: m[:-1], lambda m: m + [0],
                   lambda m: m[1:] + m[:1]):
        async def receive(bench, info, change=change):
            return change(await GOOD.receive(bench, info))
        ok, rep, why = judge(variant(receive=receive))
        assert not ok and rep["matched"] >= 11 and not rep["exact"], why


def test_control_host_reads_pin_in():
    async def receive(bench, info):
        await bench.read(M.A_PIN_IN, pop=False)
        return await GOOD.receive(bench, info)
    ok, rep, why = judge(variant(receive=receive))
    assert not ok and rep["exact"] and "PIN_IN" in why


def test_control_too_many_reads():
    async def receive(bench, info):
        for _ in range(400):
            await bench.status(0)
        return await GOOD.receive(bench, info)
    ok, rep, why = judge(variant(receive=receive))
    assert not ok and rep["exact"] and "host reads" in why


def test_control_pin_register_write_and_too_many_writes():
    async def receive(bench, info):
        await bench.write(M.A_PIN_SET, 0)
        return await GOOD.receive(bench, info)
    ok, _, why = judge(variant(receive=receive))
    assert not ok and "pin register" in why

    async def receive2(bench, info):
        for _ in range(100):
            await bench.write(M.A_FLAG_CLR, 0)
        return await GOOD.receive(bench, info)
    ok, _, why = judge(variant(receive=receive2))
    assert not ok and "host writes" in why


def test_control_never_returns():
    async def receive(bench, info):
        while True:
            await bench.status(0)
    ok, rep, why = judge(variant(receive=receive))
    assert not ok and "clock limit" in why

    async def receive2(bench, info):
        while True:
            await bench.run(100_000)
    ok, rep, why = judge(variant(receive=receive2))
    assert not ok and "clock limit" in why


def test_control_hand_in_raises_is_a_fail_and_the_signal_still_plays():
    async def receive(bench, info):
        raise RuntimeError("boom")
    b = ModelBench()
    with pytest.raises(AssertionError, match="boom"):
        asyncio.run(rx.scenario(b, random.Random("t"), H, variant(receive=receive)))
    assert b.cycles >= rx.scenario.last["signal_clocks"]


def test_control_chip_drives_a_signal_pin():
    # the same UART signal on uio[0]; the hand-in drives that pin low
    H2 = types.SimpleNamespace(**{k: getattr(H, k) for k in dir(H) if not k.startswith("__")})
    H2.CHANNELS = {"rx": 0}
    H2.stimulus = lambda msgs, rng, corner=None: [v >> 16 for v in H.stimulus(msgs, rng, corner)]

    async def setup(bench):
        await GOOD.setup(bench)
        await bench.write(M.A_PIN_CLR, 1)
        await bench.write(M.A_PIN_OE, 1)
    b = ModelBench()
    with pytest.raises(AssertionError, match="listen only"):
        asyncio.run(rx.scenario(b, random.Random("t"), H2, variant(setup=setup)))


def test_selftest_ok_on_the_example_and_judge_py_agrees():
    r = subprocess.run([sys.executable, os.path.join(STRANGER, "receive", "selftest.py"),
                        os.path.join(STRANGER, "rx", "example_uart_rx", "hidden.py")],
                       capture_output=True, text=True)
    assert r.stdout.strip().endswith("SELFTEST OK"), r.stdout[-2000:] + r.stderr[-2000:]
    r = subprocess.run([sys.executable, os.path.join(STRANGER, "judge.py"), "example_uart_rx-rx"],
                       capture_output=True, text=True)
    assert "example_uart_rx-rx: PASS" in r.stdout, r.stdout + r.stderr


def test_selftest_rejects_a_generator_without_timing_variation(tmp_path):
    src = open(os.path.join(STRANGER, "rx", "example_uart_rx", "hidden.py")).read()
    src = src.replace("scale = 1 + rng.uniform(-TOL, TOL)", "scale = 1.0") \
             .replace("rng.uniform(-0.01, 0.01) * bit", "0.0").replace("rng.uniform(0, 3)", "1.0")
    (tmp_path / "hidden.py").write_text(src)
    (tmp_path / "TASK.md").write_text("x\n")
    r = subprocess.run([sys.executable, os.path.join(STRANGER, "receive", "selftest.py"),
                        str(tmp_path / "hidden.py")], capture_output=True, text=True)
    assert "SELFTEST FAILED" in r.stdout and "SAME signal" in r.stdout


def test_shim_is_what_build_writes():
    assert open(os.path.join(STRANGER, "example_uart_rx-rx", "attempt.py")).read() == \
        rx.shim("example_uart_rx")


def test_programmer_sandbox_has_no_generator_decoder_or_judge():
    sys.path.insert(0, STRANGER)
    import receive
    task = os.path.join(STRANGER, "rx", "example_uart_rx", "TASK.md")
    files = sorted(receive.sources("programmer", "example_uart_rx"))
    assert files == sorted(["TASK.md", "docs/isa.md", "docs/programming.md", "sw/pemu/periph.py",
                            "stranger/kit/rxcommon.py", "stranger/kit/run_receive.py"]
                           + [f"sw/pemu/{f}" for f in receive.PROGRAMMER_PEMU])
    assert os.path.samefile(receive.sources("programmer", "example_uart_rx")["TASK.md"], task)
    reduced = receive.periph_reduced()
    assert "class " not in reduced and "def resolve" in reduced
    ex = receive.sources("examiner", "example_uart_rx")
    assert not any("judge" in f or "programs" in f or "handin" in f for f in ex)
