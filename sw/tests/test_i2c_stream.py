"""i2c_stream (sw/programs/i2c_stream.pasm) with its host encoder
(sw/pemu/i2c_stream.py): bus scenario, bus timeout, sigrok decode, UM10204
limits and the timing tool's verdict."""

import asyncio
import os
import shutil
import tempfile

import pytest

from pemu import independent as ind
from pemu import scenarios as sc
from pemu import sigrok, sigrok_cli
from pemu import spec_audit as a
from pemu.asm import assemble_file
from pemu.bench import ModelBench
from pemu.i2c_stream import Encoder, decode
from pemu.model import A_FLAGS
from pemu.periph import I2cTarget
from pemu.timing import analyse, shipped_cfgs

PATH = os.path.join(os.path.dirname(__file__), "..", "programs", "i2c_stream.pasm")
PROG = assemble_file(PATH)


async def play(b, enc, marks, polls=1_000_000):
    tx, rx = enc.words(), []
    for i in range(0, len(tx), 4):
        await b.send(0, tx[i:i + 4], polls=polls)
        rx += await b.drain(0, len(tx[i:i + 4]), polls)
    return decode(rx, marks)


async def scenario(b):
    """Write, pointer write + repeated START + read (ACK, ACK, NACK), a NAKed
    address; the target stretches the clock."""
    dev = b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50, stretch=7))
    await b.setup(0, PROG, 0, a.i2c_stream_cfg(1))
    await b.start(1)
    enc = Encoder()
    res = await play(b, enc, enc.transaction(0x50, write=bytes([0x10, 0xDE, 0xAD, 0xBE])))
    assert [r >> 1 for r in res] == [0xA0, 0x10, 0xDE, 0xAD, 0xBE], res
    assert [r & 1 for r in res] == [0] * 5
    assert dev.mem[0x10:0x13] == [0xDE, 0xAD, 0xBE]
    res = await play(b, enc, enc.transaction(0x50, write=b"\x10", read=3))
    assert [r >> 1 for r in res] == [0xA0, 0x10, 0xA1, 0xDE, 0xAD, 0xBE], [hex(r) for r in res]
    assert [r & 1 for r in res] == [0, 0, 0, 0, 0, 1], res
    res = await play(b, enc, enc.transaction(0x42))
    assert res == [0x42 << 2 | 1], res            # nobody answers: NACK
    await b.run(200)
    assert dev.log.count("start") == 4 and dev.log.count("stop") == 3, dev.log
    assert (await b.read(A_FLAGS)) & 2 == 0


def test_scenario():
    asyncio.run(scenario(ModelBench()))


def test_timeout_and_recovery():
    async def run(b):
        dev = b.gpio(I2cTarget(sc.SDA, sc.SCL, address=0x50))
        await b.setup(0, PROG, 0, a.i2c_stream_cfg(1))
        await b.start(1)
        dev.hang = True                                  # target holds SCL low
        enc = Encoder()
        enc.transaction(0x50, write=b"\x00")
        await b.send(0, enc.words())
        await b.run(6000)
        assert (await b.read(A_FLAGS)) & 2, "bus error flag not set"
        await b.write(A_FLAGS, 0)
        dev.hang = False
        await b.run(3000)
        while True:                                      # drop the failed transfer's samples
            try:
                await b.drain(0, 1, 200)
            except Exception:
                break
        res = await play(b, enc, enc.transaction(0x50, write=b"\x00"))
        assert [r & 1 for r in res] == [0, 0], res       # the bus works again
        assert (await b.read(A_FLAGS)) & 2 == 0
    asyncio.run(run(ModelBench()))


def test_encoder_rejects_open_transfer():
    enc = Encoder()
    enc.transaction(0x50, write=b"\x01", stop=False)
    with pytest.raises(ValueError):
        enc.words()


WANT = (["Start", "Address write: 50", "Write", "ACK", "Data write: 10", "ACK", "Data write: DE", "ACK",
         "Data write: AD", "ACK", "Data write: BE", "ACK", "Stop"] +
        ["Start", "Address write: 50", "Write", "ACK", "Data write: 10", "ACK", "Start repeat",
         "Address read: 50", "Read", "ACK", "Data read: DE", "ACK", "Data read: AD", "ACK",
         "Data read: BE", "NACK", "Stop"] +
        ["Start", "Address write: 42", "Write", "NACK", "Stop"])
NAMES = {"start", "repeat-start", "stop", "ack", "nack", "address-read", "address-write",
         "data-read", "data-write"}
CHANNELS = {"scl": sc.SCL, "sda": sc.SDA}


@pytest.fixture(scope="module")
def trace():
    return ind.record(scenario, after=300)


def test_sigrok_standin(trace):
    r = sigrok.decode("i2c", trace, CHANNELS, ind.CLOCK)
    ind.expect([t for *_, t in ind.anns(r, NAMES)], WANT, "i2c")
    ind.no_problems(r)


CLI = os.environ.get("SIGROK_CLI") or shutil.which("sigrok-cli")


@pytest.mark.skipif(not CLI, reason="sigrok-cli not installed")
def test_sigrok_cli(trace):
    entry = sigrok_cli.describe("i2c", CHANNELS, ind.CLOCK, {}, ())
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "i2c_stream.sr")
        sigrok_cli.write_sr(path, trace, ind.CLOCK)
        rows, info = sigrok_cli.run_cli(entry, path, CLI)
    assert info["rc"] == 0, info
    got = [text for ss, es, dec, cls, text in sorted(rows) if cls in NAMES]
    assert got == WANT, got


@pytest.mark.parametrize("mode", ["Sm", "Fm"])
@pytest.mark.parametrize("clock", [50e6, 66e6])
def test_um10204(clock, mode):
    _, m = a.i2c_stream_run(clock, mode)
    for lim in a._i2c_limits(mode):
        v = m[lim.param]
        assert v, lim.param
        assert lim.lo is None or min(v) >= lim.lo, (lim.param, min(v), lim.lo)
        assert lim.hi is None or max(v) <= lim.hi, (lim.param, max(v), lim.hi)


def test_timing_tool_qualifies():
    for cfg in shipped_cfgs("i2c_stream"):
        res = analyse(PROG, cfg)
        assert res.complete and res.writes_pins and not res.flags, res.flags


def test_timing_soundness_brute_force():
    """The soundness check of tests/test_timing_sound.py on this program: runs
    that differ only in the TX words write pins, set flags and move FIFO
    levels on the same ticks (the environment, SCL included, held equal)."""
    from test_timing_sound import trace
    for cfg in shipped_cfgs("i2c_stream"):
        for env in range(12):
            base = trace(PROG, cfg, ("i2c_stream", env), 0, ticks=600)[0]
            for d in range(1, 8):
                assert trace(PROG, cfg, ("i2c_stream", env), d, ticks=600)[0] == base, (env, d)
