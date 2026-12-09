# SPDX-License-Identifier: Apache-2.0
"""v6 pipeline timing and collisions at the core's register-bus boundary."""

import itertools
import random
from collections import Counter
from functools import lru_cache

import cocotb
from cocotb.triggers import Timer

from pemu import Core, assemble
from pemu.model import (
    A_BANK, A_CTRL, A_CTRL2, A_DMA0, A_DMA1, A_FLAGS, A_FLAG_CLR, A_FLAG_SET, A_IMEM_PAGE,
    A_IMEM_SEL, A_MAC_CTRL, A_RAM_ADDR, A_RAM_DATA, R_CLKDIV, R_FIFO, R_PROG, R_TIMEOUT,
    R_TRAP, R_X, dma_word, engine_base,
)
from test_cosim import power_up


@lru_cache(None)
def word(asm):
    (value,) = assemble(asm).code
    return value


def value(handle):
    return int(handle.value)


class Bench:
    """One power-up per test. Subsequent reset edges retain the same SRAMs."""

    def __init__(self, dut):
        self.dut = dut
        self.core = dut.dut
        self.model = Core()
        self.cycle = 0
        self.case = ""
        dut.clk.value = 0
        dut.bus_re.value = dut.bus_rc.value = 0
        power_up(dut, self.model)

    async def edge(self, addr=0, data=None, *, reset=False, pre=False, pins=0):
        d = self.dut
        d.rst_n.value = int(not reset)
        d.bus_we.value = int(data is not None)
        d.bus_pre.value = int(pre)
        d.bus_addr.value = addr
        d.bus_wdata.value = data or 0
        d.pins_ext.value = pins
        await Timer(10, unit="ns")
        d.clk.value = 1
        self.model.clock(pins >> 8, pins & 255, addr=addr, we=data is not None, wdata=data or 0,
                         pre=pre, rst_n=not reset)
        await Timer(10, unit="ns")
        d.clk.value = 0
        self.cycle += 1
        ctx = (self.case, self.cycle, addr, data, reset)
        for i, e in enumerate(self.model.engines):
            rtl = getattr(self.core, f"u_e{i}")
            for reg in ("pc", "delay", "iv", "annul", "page_prefix", "page", "divcnt", "stalled",
                        "to_cnt", "timed_out", "armed", "x", "y", "osr", "isr"):
                assert value(getattr(rtl, reg)) == getattr(e, reg), (ctx, i, reg)
            assert value(rtl.time_cnt) == e.time, (ctx, i, "TIME")
            if e.iv and not self.model.freeze[i]:
                assert value(rtl.iq) == self.model.imem[i][e.fetch_index()] == e.iq, (ctx, i, e.pc)
            assert value(rtl.tx_count) == len(e.txf), (ctx, i, "TX level")
            if e.txf:
                assert value(rtl.tx_head) == e.txf[0], (ctx, i, "TX head")
        assert value(self.core.flags) == self.model.flags, ctx
        if self.model.pram_dout is not None:
            assert value(self.core.host_rdata) == self.model.pram_dout, (ctx, "host snapshot")
        if self.model.pram_rdata is not None:
            assert value(self.core.pram_rdata) == self.model.pram_rdata, (ctx, "registered response")
        assert value(self.core.u_mac.rdq) == self.model.mac.rdq, (ctx, "MAC RDQ")

    async def idle(self, clocks):
        for _ in range(clocks):
            await self.edge()

    async def program(self, instructions):
        for addr, asm in instructions.items():
            await self.edge(addr, word(asm))


@cocotb.test()
async def redirect_timing(dut):
    """Measure from evaluation to evaluation, including a wrap at word 511."""
    b = Bench(dut)
    base = engine_base(0)
    # PC 1 evaluates the instruction. Use distinct trap, bottom and general targets.
    cases = [
        ("nop", "jmp 1", 1, False), ("nop", "jmp 2", 2, False),
        ("nop", "jmp 5", 5, False), ("nop", "jmp 6", 6, False),
        ("nop", "jmp 39", 39, True), ("nop", "jmp !x, 39", 2, True),
        ("skip xodd", "jmp 39", 2, True), ("skip xodd", "jmp 5", 2, False),
        ("page 7", "jmp 63", 511, True), ("page 0", "jmp 5", 5, True),
        ("nop", "mov pc, x", 5, True), ("nop", "out pc, 6", 0, True),
        ("skip xodd", "mov pc, x", 2, True), ("skip xodd", "out pc, 6", 2, True),
        ("nop", "wait 1 gpio 0 timeout", 5, False), ("skip xodd", "wait 1 gpio 0", 2, False),
    ]
    for (prefix, op, dest, general), div, delay in itertools.product(cases, (0, 1, 3), (0, 1, 3)):
        b.case = (prefix, op, div, delay)
        await b.edge(reset=True)
        await b.edge(A_IMEM_SEL, 1)
        await b.program({0: prefix, 1: f"{op} [{delay}]", 2: "set y, 2", 5: "set y, 5",
                         6: "set y, 6", 39: "set y, 7"})
        await b.edge(A_IMEM_PAGE, 7)
        await b.program({63: "set y, 31"})
        # A wrap top of 62 leaves the sequential successor to word 511 at zero.
        await b.edge(base + R_PROG, 62 << 10 | 6 << 4)
        await b.edge(base + R_TRAP, 5)
        await b.edge(base + R_TIMEOUT, 0)
        await b.edge(base + R_CLKDIV, div)
        await b.edge(base + R_X, 5)
        await b.edge(A_CTRL, 1)
        period = div + 1
        await b.idle(2 * period - 1)
        e = dut.dut.u_e0
        assert (value(e.pc), value(e.f_eval)) == (1, 1), b.case
        await b.edge()
        assert value(e.pc) == dest, b.case
        trapped = op.endswith("timeout")
        interval = period if trapped else max(2 if general else 1, period * (1 + delay))
        for offset in range(1, interval + 1):
            assert value(e.f_eval) == (offset == interval), (b.case, offset)
            await b.edge()
        if dest == 511:
            assert (value(e.y), value(e.pc)) == (31, 0), b.case


@cocotb.test()
async def write_around_redirect(dut):
    """Overwrite the branch, its sequential prefetch, or either resident vector."""
    b = Bench(dut)
    base = engine_base(0)
    for (op, dest), offset, patch in itertools.product(
        [("jmp 7", 7), ("jmp 4", 4), ("jmp !x, 7", 2), ("wait 1 gpio 0 timeout", 4),
         ("nop", 5)], (-1, 0, 1, 2), (1, 2, 4, 5, 7)
    ):
        b.case = (op, offset, patch)
        await b.edge(reset=True)
        await b.edge(A_IMEM_SEL, 1)
        await b.program({0: "set x, 1", 1: op, 2: "set y, 2", 3: "jmp 3",
                         4: "set y, 4", 5: "set y, 5", 6: "jmp 6",
                         7: "set y, 7", 8: "jmp 8"})
        # For NOP, PC 1 is WRAP_TOP, so the sequential prefetch is bottom.
        await b.edge(base + R_PROG, (1 if op == "nop" else 63) << 10 | 5 << 4)
        await b.edge(base + R_TRAP, 4)
        await b.edge(base + R_TIMEOUT, 0)
        await b.idle(3)
        await b.edge(A_CTRL, 1)
        await b.idle(1 + offset)
        e = dut.dut.u_e0
        await b.edge(patch, word("set y, 29"))  # W still evaluates the old IQ
        held_pc, held_time = value(e.pc), value(e.time_cnt)
        if offset == 0:
            assert held_pc == dest, b.case
        for tick in range(1, 5):
            assert not value(e.f_eval), (b.case, tick)
            await b.edge()
            assert value(e.pc) == held_pc, (b.case, tick)
            if tick == 1:
                assert value(e.time_cnt) == held_time, b.case
        assert value(e.f_eval), b.case
        await b.edge()
        if held_pc == patch:
            assert value(e.y) == 29, b.case
        await b.idle(2)


@cocotb.test()
async def pulse_on_redirect(dut):
    """Schedule registered CTRL pulses at retirement, refill, or the target."""
    b = Bench(dut)
    e = dut.dut.u_e0
    for pulse, offset in itertools.product((0x40, 0x10, 0x50), (0, 1, 2)):
        b.case = (pulse, offset)
        await b.edge(reset=True)
        await b.program({0: "set x, 1", 1: "jmp 7", 7: "set y, 19"})
        await b.idle(5)
        # Disabled engine. Three adjacent CTRL writes permit a STEP every clock.
        await b.edge(A_CTRL, 0x40)
        await b.edge(A_CTRL, pulse if offset == 0 else 0x40)  # PC 0
        await b.edge(A_CTRL, pulse if offset == 1 else 0x40)  # PC 1
        restarted = bool(pulse & 0x10)
        assert value(e.pc) == (0 if restarted and offset == 0 else 7), b.case
        assert value(e.delay) == 0, b.case
        await b.edge(A_CTRL, pulse if offset == 2 else 0x40)  # refill edge
        assert value(e.time_cnt) == (0 if restarted and offset < 2 else 2), b.case
        await b.edge()  # target or restart
        if restarted:
            assert (value(e.y), value(e.pc)) == (0, 1 if offset == 0 else 0), b.case
        else:
            assert (value(e.time_cnt), value(e.y)) == (3, 19), b.case


@cocotb.test()
async def wait_across_live_patch(dut):
    """Release a stalled flag WAIT at each edge of its successor's refill."""
    b = Bench(dut)
    e = dut.dut.u_e0
    for release in range(1, 7):
        b.case = ("wait", release)
        await b.edge(reset=True)
        await b.program({0: "wait 1 flag 3", 1: "set y, 3"})
        await b.idle(4)
        await b.edge(A_CTRL, 1)
        await b.edge()
        assert value(e.stalled)
        await b.edge(1, word("set y, 25"))
        # A host SET at W+k first satisfies a WAIT at W+k+1.
        retire = max(5, release + 1)
        for k in range(1, retire + 2):
            if k == release:
                await b.edge(A_FLAG_SET, 8)
            else:
                await b.edge()
            assert value(e.pc) == (0 if k < retire else 1 if k == retire else 2), b.case
            assert value(b.core.flags) == (8 if release <= k < retire else 0), b.case
        assert value(e.y) == 25, b.case


@cocotb.test()
async def three_engine_flag_order(dut):
    """Align E0/E1 STEP with E2's first enabled tick, then collide with the host."""
    b = Bench(dut)
    ops = ("set flag, 2", "clr flag, 2", "wait 1 flag 2")
    for actions, old, host in itertools.product(itertools.product(ops, repeat=3), (0, 4),
                                                (None, A_FLAGS, A_FLAG_SET, A_FLAG_CLR)):
        b.case = (actions, old, host)
        await b.edge(reset=True)
        for i, asm in enumerate(actions):
            await b.edge(A_IMEM_SEL, 1 << i)
            await b.program({0: asm})
        await b.edge(A_FLAGS, old | 0x80)
        await b.idle(4)
        # CLKDIV=1 puts E2's first tick two edges after its enable write.
        await b.edge(A_BANK, 1)
        await b.edge(engine_base(2) + R_CLKDIV, 1)
        await b.edge(A_CTRL2, 1)
        await b.edge(A_CTRL, 0xC0)
        if host is None:
            await b.edge()
        else:
            await b.edge(host, 4)
        flags = old | 0x80
        for i, asm in enumerate(actions):
            retires = asm != ops[2] or bool(old)
            assert value(getattr(b.core, f"pc{i}")) == int(retires), b.case
            if asm == ops[0]:
                flags |= 4
            elif retires:
                flags &= ~4
        if host == A_FLAGS:
            flags = 4
        elif host == A_FLAG_SET:
            flags |= 4
        elif host == A_FLAG_CLR:
            flags &= ~4
        assert value(b.core.flags) == flags, b.case


@cocotb.test()
async def packet_return_collisions(dut):
    """Tag reads by grant edge and memory value, before later writers can change them."""
    b = Bench(dut)
    ram = (0x8100, 0xA123, 0xD234, 0xD345, 0xD456)
    for pre_edge, dma_start, cut in itertools.product((1, 2, 3), (0, 1, 3), (None, *range(1, 8))):
        if pre_edge == dma_start:
            continue  # the host bus can issue only one operation per edge
        b.case = ("packet", pre_edge, dma_start, cut)
        await b.edge(reset=True)
        await b.program({0: "mput mac.rd, x", 1: "mget y, mac.rdq", 2: "jmp 2"})
        await b.edge(engine_base(0) + R_X, 1)
        for w in ram:
            await b.edge(A_RAM_DATA, w)
        await b.edge(A_RAM_ADDR, 0)
        await b.edge(A_RAM_DATA, pre=True)
        await b.edge()
        await b.edge(A_RAM_ADDR, 2)  # overwrite this address after the host pre-read
        await b.edge(A_MAC_CTRL, 4)
        await b.edge(A_CTRL, 1)

        # Read schedule independent of the grant and pipeline signals in the RTL.
        words = list(ram)
        host_word, mac_word, fifo = ram[0], 0, []
        mac_waiting, dma_count = False, 0
        issued = {}
        for t in range(10):
            reset = t == cut
            pre = t == pre_edge
            write_ram = t == 4
            if pre:
                addr, data = A_RAM_DATA, None
            elif write_ram:
                addr, data = A_RAM_DATA, 0xF444
            elif t == dma_start:
                addr, data = A_DMA0, dma_word(3, 2, False)
            else:
                addr, data = 0, None

            if not reset:
                if pre:
                    issued[t] = ("host", words[2])
                elif write_ram:
                    words[2] = data
                elif dma_count:
                    issued[t] = ("dma", words[5 - dma_count])
                    dma_count -= 1
                elif mac_waiting:
                    issued[t] = ("mac", words[1])
                    mac_waiting = False
                if addr == A_DMA0:
                    dma_count = 2
                if t == 0:
                    mac_waiting = True  # RD command accepted on this edge
                if t - 1 in issued and issued[t - 1][0] == "host":
                    host_word = issued[t - 1][1]
                client, payload = issued.get(t - 2, (None, None))
                if client == "dma":
                    fifo.append(payload)
                elif client == "mac":
                    mac_word = payload

            await b.edge(addr, data, reset=reset, pre=pre)
            if reset:
                mac_word, fifo = 0, []
            assert value(b.core.u_mac.rdq) == mac_word, (b.case, t)
            assert value(b.core.u_e0.tx_count) == len(fifo), (b.case, t)
            # This engine never pops TX, and reset put its write pointer at zero.
            for slot, expected in enumerate(fifo):
                assert value(b.core.u_e0.u_txf.mem[slot]) == expected, (b.case, t, slot)
            assert value(b.core.host_rdata) == host_word, (b.case, t)
            if reset:
                # Idle after reset so an old response would be visible.
                await b.idle(4)
                assert value(b.core.host_rdata) == host_word, b.case
                assert value(b.core.u_mac.rdq) == value(b.core.u_e0.tx_count) == 0, b.case
                break
        else:
            assert value(b.core.u_e0.y) == ram[1], b.case
            assert value(b.core.u_pram.mem[2]) == 0xF444, b.case


@cocotb.test()
async def annulled_page_at_wrap(dut):
    """PC 511 annuls PAGE, wraps to 63, then executes the same JMP twice."""
    b = Bench(dut)
    await b.edge(reset=True)
    await b.edge(A_IMEM_SEL, 1)
    # ORIGIN=60 rotates the low six address bits within each page.
    await b.program({60: "page 7", 61: "jmp 62", 59: "jmp 63"})
    await b.edge(A_IMEM_PAGE, 7)
    await b.program({58: "skip x==y", 59: "page 3"})
    base = engine_base(0)
    await b.edge(base + R_PROG, (63 << 10) | (63 << 4) | 15)
    await b.edge(base + R_TRAP, 7 << 9)  # full WRAP_TOP=511, WRAP_BOTTOM=63
    await b.idle(3)
    await b.edge(A_CTRL, 1)
    e = dut.dut.u_e0
    # (post-edge PC, invalid/refilling, PAGE-prefix scheduling bit)
    for expected in [(1, 0, 1), (510, 1, 0), (510, 0, 0), (511, 0, 0),
                     (63, 0, 1), (63, 1, 0), (63, 0, 0), (63, 0, 0)]:
        await b.edge()
        assert (value(e.pc), 1 - value(e.iv), value(e.page_prefix)) == expected
        if expected == (63, 0, 1):
            assert value(e.page) == 0  # cancelled PAGE must not jump to page 3


@cocotb.test()
async def reset_on_execute_or_fill(dut):
    """Interrupt delay, retry, annul, redirect or cache fill with a single reset edge."""
    b = Bench(dut)
    e = dut.dut.u_e0
    for op, offset in itertools.product(("page 1", "skip x==y", "jmp 7 [3]",
                                         "wait any edge 0 timeout", "pull block"), range(8)):
        b.case = ("reset", op, offset)
        await b.edge(reset=True)
        await b.program({0: "set y, 27", 1: op, 2: "jmp 7", 7: "jmp 7"})
        await b.edge(engine_base(0) + R_TIMEOUT, 2)
        await b.edge(engine_base(0) + R_TRAP, 7)
        await b.idle(4)
        await b.edge(A_CTRL, 1)
        await b.edge()
        await b.idle(offset)
        # A write on the reset edge must not replace word zero.
        await b.edge(0, word("set y, 13"), reset=True)
        assert (value(e.iv), value(e.pc), value(e.time_cnt), value(e.y)) == (0, 0, 0, 0)
        await b.edge(A_CTRL, 1)
        for _ in range(2):
            await b.edge()
            assert value(e.time_cnt) == value(e.y) == 0, b.case
        await b.edge()
        assert (value(e.pc), value(e.time_cnt), value(e.y)) == (1, 1, 27), b.case


@cocotb.test()
@cocotb.parametrize(seed=[103, 2029, 65521])
async def random_fetch_collisions(dut, seed):
    """Bias live writes to addresses in flight. Re-enable after every warm reset."""
    b = Bench(dut)
    rng = random.Random(seed)
    hits = Counter()
    b.case = ("random", seed)
    base = engine_base(0)
    ops = ["nop", "jmp 0", "jmp 4", "jmp 7", "jmp !x, 3", "out pc, 6", "mov pc, x",
           "skip flag 0", "page 0", "wait 1 flag 0 timeout", "set x, 7", "set flag, 0",
           "pull block", "mov y, time"]
    await b.edge(reset=True)
    for pc in range(64):
        await b.edge(pc, word(rng.choice(ops)))
    for epoch in range(32):
        await b.edge(reset=True)
        await b.edge(A_IMEM_SEL, rng.choice((1, 3)))
        await b.edge(base + R_PROG, (rng.randrange(4, 16) << 10) | (rng.randrange(8) << 4)
                     | rng.choice((0, 1, 15)))
        await b.edge(base + R_TIMEOUT, rng.randrange(4))
        await b.edge(base + R_TRAP, rng.randrange(8))
        await b.edge(A_CTRL, 3)
        for t in range(rng.randrange(60, 121)):
            b.case = (seed, epoch, t)
            e = b.model.engines[0]
            r = rng.randrange(100)
            addr, data = 0, None
            if r < 12:
                pc = rng.choice((e.pc, e.next_pc(e.pc), e.trap_addr, e.wrap_bottom))
                addr, data = e.fetch_index(pc) & 63, word(rng.choice(ops))
                hits["patch_valid" if e.iv else "patch_invalid"] += 1
            elif r < 21:
                addr, data = A_CTRL, rng.choice((0x40, 0x50, 0x11, 0x43, 3))
            elif r < 25:
                addr, data = base + R_CLKDIV, rng.randrange(4)
            elif r < 28:
                addr, data = base + R_TRAP, rng.randrange(8)
            elif r < 31:
                addr, data = base + R_PROG, rng.randrange(1 << 16)
            elif r < 36:
                addr, data = rng.choice((A_FLAG_SET, A_FLAG_CLR)), 1
            elif r < 38:
                addr, data = base + R_FIFO, rng.randrange(65536)
            hits["retry"] += e.stalled and e.iv
            hits["restart_invalid"] += not e.iv and b.model.pulses[0][0]
            hits["step_invalid"] += not e.iv and b.model.pulses[1][0] and not b.model.enabled(0)
            await b.edge(addr, data, pins=rng.randrange(65536))
    assert all(hits[k] for k in ("patch_valid", "patch_invalid", "retry", "restart_invalid",
                                 "step_invalid")), (seed, hits)
    dut._log.info("seed %d, %d clocks, observed %s", seed, b.cycle, dict(hits))


@cocotb.test()
async def divided_clock_patch_phases(dut):
    """Patch just one of two identical loops at every phase of their redirect period."""
    b = Bench(dut)
    old, new = word("mov y, time"), word("set y, 29")
    for div, delay in itertools.product(range(4), (0, 2)):
        period = div + 1
        spacing = max(2, period * (1 + delay))
        # Baseline loop: PC 0 makes a general jump to 7; PC 7 wraps to 0.
        for phase in range(spacing + period):
            b.case = (div, delay, phase)
            await b.edge(reset=True)
            await b.program({0: f"jmp 7 [{delay}]", 7: "mov y, time"})
            for i in (0, 1):
                await b.edge(engine_base(i) + R_CLKDIV, div)
                await b.edge(engine_base(i) + R_PROG, 7 << 10)
            await b.edge(A_IMEM_SEL, 1)
            await b.idle(3)
            await b.edge(A_CTRL, 3)
            # W runs through every edge from the first JMP to the second.
            # CLKDIV/positive delays can keep either IQ valid or invalid at W.
            write_at = period + phase
            seen_new = False
            for t in range(1, write_at + spacing + 2 * period + 7):
                await b.edge(7, new if t == write_at else None)
                if t < period:
                    assert value(b.core.pc1) == 0, b.case
                else:
                    pos = (t - period) % (spacing + period)
                    assert value(b.core.pc1) == (7 if pos < spacing else 0), (b.case, t)
                    if pos == spacing:
                        assert value(b.core.u_e1.y) == value(b.core.u_e1.time_cnt) - 1, b.case
                if t < write_at:
                    assert value(b.core.pc0) == value(b.core.pc1), b.case
                if write_at <= t < write_at + 4:
                    assert not value(b.core.u_e0.f_eval), (b.case, t)
                if t >= write_at + 4 and value(b.core.pc0) == 7 and value(b.core.u_e0.iv):
                    assert value(b.core.u_e0.iq) == new, (b.case, t)
                seen_new |= value(b.core.u_e0.y) == 29
                if value(b.core.pc1) == 7 and value(b.core.u_e1.iv):
                    assert value(b.core.u_e1.iq) == old, (b.case, t)
            assert seen_new, b.case


@cocotb.test()
async def rx_dma_overwrites_contended_word(dut):
    """One address, three clients. The host snapshot can straddle the RX DMA write."""
    b = Bench(dut)
    before, after = 0x1234, 0xCAFE
    for pre_edge in (1, 2, 3, 4):
        b.case = ("rx_dma", pre_edge)
        await b.edge(reset=True)
        await b.edge(A_IMEM_SEL, 1)
        await b.program({0: "mput mac.rd, x", 1: "mget y, mac.rdq", 2: "jmp 2"})
        await b.edge(A_IMEM_SEL, 2)
        await b.program({0: "mov isr, x", 1: "push", 2: "jmp 2"})
        await b.edge(engine_base(1) + R_X, after)
        await b.edge(A_RAM_DATA, before)
        await b.edge(A_RAM_ADDR, 0)
        await b.edge(A_MAC_CTRL, 4)
        await b.edge(A_CTRL, 2)
        await b.idle(3)
        assert value(b.core.u_e1.rx_count) == 1
        await b.edge(A_CTRL, 1)
        await b.edge(A_DMA1, dma_word(0, 1, True))  # RD executes, DMA becomes eligible
        dma_edge = 2 if pre_edge == 1 else 1
        mac_edge = 3 if pre_edge <= 2 else 2
        for t in range(1, 7):
            await b.edge(A_RAM_DATA, pre=t == pre_edge)
            assert value(b.core.u_pram.mem[0]) == (after if t >= dma_edge else before), b.case
            assert value(b.core.u_e0.y) == (after if t >= mac_edge + 3 else 0), (b.case, t)
            if t > pre_edge:
                assert value(b.core.host_rdata) == (before if pre_edge < dma_edge else after), b.case
