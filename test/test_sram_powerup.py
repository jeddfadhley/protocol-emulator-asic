# SPDX-License-Identifier: Apache-2.0
"""Check +pemu_meminit in a fresh tb_core process before any bench fills RAM."""

import cocotb
from cocotb.triggers import Timer

from test_cosim import CORE_SRAMS, review_bus


def seeded_words(path, seed, count):
    mask = 0xffffffff
    state = 0x811c9dc5 ^ (seed & mask)
    # The packed %m string is consumed least-significant byte first.
    for byte in reversed(path.encode("ascii")):
        state = ((state ^ byte) * 0x01000193) & mask
    state = state or 1
    for _ in range(count):
        state ^= (state << 13) & mask
        state ^= state >> 17
        state ^= (state << 5) & mask
        yield state >> 16


@cocotb.test(skip="pemu_meminit" not in cocotb.plusargs)
async def test_seeded_sram_powerup(dut):
    seed = int(cocotb.plusargs["pemu_meminit"])
    await Timer(1, unit="ns")
    for name, _, depth in CORE_SRAMS:
        ram = getattr(dut.dut, name)
        expected = seeded_words(f"tb_core.dut.{name}", seed, depth + 1)
        for address in range(depth):
            assert int(ram.mem[address].value) == next(expected), (seed, name, address)
        assert int(ram.q.value) == next(expected), (seed, name, "registered output")


@cocotb.test(skip="pemu_meminit_x" not in cocotb.plusargs)
async def test_unknown_sram_powerup(dut):
    """Host initialization recovers the first and last packet words after X startup."""
    from pemu.model import A_RAM_ADDR, A_RAM_DATA, Core

    await Timer(1, unit="ns")
    if cocotb.SIM_NAME == "Icarus Verilog":
        for name, _, depth in CORE_SRAMS:
            ram = getattr(dut.dut, name)
            for addr in range(depth):
                assert str(ram.mem[addr].value).upper() == "X" * 16, (name, addr)
            assert str(ram.q.value).upper() == "X" * 16, name

    cycle = await review_bus(dut)
    model = Core()
    for addr, value in ((A_RAM_ADDR, 1023), (A_RAM_DATA, 0x1234), (A_RAM_DATA, 0xabcd)):
        await cycle(addr, write=value)
        model.clock(we=True, addr=addr, wdata=value)
    for addr, value in ((0, 0xabcd), (1023, 0x1234)):
        await cycle(A_RAM_ADDR, write=addr)
        model.clock(we=True, addr=A_RAM_ADDR, wdata=addr)
        await cycle(A_RAM_DATA, pre=True)
        model.clock(addr=A_RAM_DATA, pre=True)
        assert await cycle(A_RAM_DATA, load=True) == model.read(A_RAM_DATA) == value
        model.clock(addr=A_RAM_DATA, re=True)
