"""The board API (sw/ttboard/chronium.py, sw/board/pemu_board.py) with all
three engines, and program switching, on the reference model.

Engine 2's register block and DMA channel sit behind BANK.ENG (isa.md,
"Register map"); before this the driver computed 0x40 + 16 * 2 = 0x60 and
reached CTRL/FLAG_CLR/PIN_LATE instead. The switching tests check that a
program loaded over another one inherits no DMA, PIN_OE, flags or FIFO words.
"""

import os
import sys

import pytest

from pemu.host import EngineConfig, config_writes, load_writes, reset_writes
from pemu.model import A_BANK, is_port
from pemu.scenarios import program

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "board"))
sys.path.insert(0, os.path.join(HERE, "..", "ttboard"))

import pemu_board  # noqa: E402
from test_board_driver import ModelLink  # noqa: E402

PIN = 12
DIV = 3                     # 8 ticks a bit: 32 clocks a bit, 320 a byte


class RecordLink(ModelLink):
    """ModelLink that also records every register write as (addr, value)."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.writes = []

    def transfer(self, data):
        cmd, payload = data[0], data[1:]
        if not cmd & 0x80:
            addr = cmd & 0x7F
            for i in range(0, len(payload), 2):
                self.writes.append((addr, payload[i] << 8 | payload[i + 1]))
                if addr == A_BANK:
                    bank = payload[i] << 8 | payload[i + 1]
                else:
                    bank = self.core.bank
                if not is_port(addr, bank, self.core.n):
                    addr = (addr + 1) & 0x7F
        return super().transfer(data)


def tx_cfg(pin=PIN):
    return EngineConfig(clkdiv=DIV, out_base=pin, set_base=pin, set_count=1, out_right=True, x=7)


def rx_cfg(pin=PIN):
    return EngineConfig(clkdiv=DIV, in_base=pin, jmp_pin=pin, in_right=True)


def load(chip, engines, pin_out=1 << PIN):
    """engines: {engine: (program name, cfg)}; started with loopback."""
    chip.reset_state(pin_out)
    mask = 0
    for e, (name, cfg) in engines.items():
        prog = program(name)
        for a, v in load_writes(e, prog, 0) + config_writes(e, prog, 0, cfg):
            chip.write(a, v)
        mask |= 1 << e
    chip.start(mask, loopback=True)
    return mask


def test_reset_state_matches_host_reset_writes():
    link = RecordLink(idle_clocks=1)
    pemu_board.Pemu(link).reset_state(0x1234)
    assert link.writes == reset_writes(0x1234)


def test_three_engines_rx_on_engine_2_with_dma():
    """Engine 0 sends; engines 1 and 2 both receive the same line, engine 2
    through its own RX DMA channel into the packet RAM."""
    chip = pemu_board.Pemu(ModelLink(idle_clocks=100))
    chip.check()
    load(chip, {0: ("uart_tx", tx_cfg()), 1: ("uart_rx", rx_cfg()), 2: ("uart_rx", rx_cfg())})
    assert chip.ctrls() == (0b111, 1)
    sent = [0x55, 0xAA, 0x00, 0xFF, 0x3C]
    chip.dma(2, 40, len(sent), rx=True)
    got1 = []
    for b in sent:
        chip.push(0, b)
        got1.append(chip.pop(1))
    assert got1 == sent
    for _ in range(20):
        chip.status(2)                      # banked read; lets the last byte land
    assert chip.ram_read(40, len(sent)) == sent
    assert chip.link.core.dch[2].count == 0
    assert (chip.status(2) >> 8) & 7 == 0   # every byte went to the RAM, none left in the FIFO
    assert chip.link.core.bank == 0         # banked accesses put BANK back


def test_three_engines_tx_on_engine_2_push_and_dma():
    """Engine 2 sends (from push(2) and then from its TX DMA channel);
    engines 0 and 1 both receive it."""
    chip = pemu_board.Pemu(ModelLink(idle_clocks=100))
    load(chip, {0: ("uart_rx", rx_cfg()), 1: ("uart_rx", rx_cfg()), 2: ("uart_tx", tx_cfg())})
    assert chip.ctrls() == (0b111, 1)       # EN0, EN1, LOOPBACK; EN2
    pushed = [0x12, 0x34]
    for b in pushed:
        chip.push(2, b)
    assert [chip.pop(0) for _ in pushed] == pushed
    assert [chip.pop(1) for _ in pushed] == pushed
    dma = [0xC3, 0x5A, 0x7E]
    chip.ram_write(10, dma)
    chip.dma(2, 10, len(dma))
    assert [chip.pop(0) for _ in dma] == dma
    assert [chip.pop(1) for _ in dma] == dma
    assert chip.link.core.dch[2].count == 0


def test_engine_2_register_access_is_banked():
    chip = pemu_board.Pemu(ModelLink(idle_clocks=1))
    core = chip.link.core
    chip.reg_write(2, 0x9, 0x1234)              # engine 2's X
    assert core.engines[2].x == 0x1234 and core.engines[0].x == 0 and core.flags == 0
    assert chip.reg_read(2, 0x9) == 0x1234 and chip.reg_read(0, 0x9) == 0
    assert core.bank == 0
    with pytest.raises(ValueError):
        chip.status(3)
    with pytest.raises(ValueError):
        chip.dma(3, 0, 1)
    with pytest.raises(ValueError):
        pemu_board.engine_base(2)


def test_switching_programs_inherits_nothing():
    """VGA (DMA forever, uio drivers on) then UART_TX: the reproduction in
    the review left PIN_OE = 0xFF and both DMA counts running."""
    chip = pemu_board.Pemu(ModelLink(idle_clocks=50))
    chip.load_demo("VGA")
    core = chip.link.core
    assert core.pin_oe and any(ch.count for ch in core.dch)
    core.flags = 0xA5
    chip.load_demo("UART_TX")
    assert core.pin_oe == 0
    assert all(ch.count == 0 for ch in core.dch)
    assert core.flags == 0
    assert all(not e.txf and not e.rxf for e in core.engines)
    assert chip.ctrls() == (1, 0)
    assert (core.pin_out >> PIN) & 1                    # UART idle level
    chip.uart_print("ok")                               # and it still works


def test_loader_switching_and_engine_2_only_lost_state(monkeypatch):
    """chronium.Chronium over the model: VGA then HELLO inherits nothing; an
    engine-2-only program is checked through CTRL2 (CTRL alone reads 0)."""
    import chronium
    import mkprograms
    chip = chronium.Chronium(ModelLink(idle_clocks=50))
    chip.load("VGA")
    chip.load("HELLO")
    core = chip.board.core
    assert core.pin_oe == 0 and all(ch.count == 0 for ch in core.dch)
    prog = os.path.join(HERE, "..", "programs", "uart_tx.pasm")
    name, desc, check, writes = mkprograms.custom(
        "E2", [("2", prog, "clkdiv=3,out_base=12,set_base=12,set_count=1,out_right=1,x=7")],
        pin_set=1 << PIN)
    assert check == (0, 1)
    monkeypatch.setitem(chronium.PROGRAMS, "E2", (desc, check, tuple(mkprograms.bursts(writes))))
    chip.load("E2")
    assert chip.is_loaded() and chip.ctrls() == (0, 1)
    chip.write(chronium.A_CTRL2, 0)                    # engine 2 lost
    assert not chip.is_loaded()


def test_loader_idle_levels_before_pin_oe():
    """mkprograms: PIN_OUT (the idle levels) is written before any PIN_OE
    that turns a driver on."""
    import mkprograms
    from pemu.model import A_PIN_OE, A_PIN_OUT
    prog = os.path.join(HERE, "..", "programs", "uart_tx.pasm")
    *_, writes = mkprograms.custom("M", [("0", prog, "clkdiv=3,out_base=0,set_base=0,set_count=1")],
                                   pin_set=0x01, pin_oe=0x01)
    i_out = writes.index((A_PIN_OUT, 0x01))
    i_oe = [i for i, (a, v) in enumerate(writes) if a == A_PIN_OE and v]
    assert i_oe and i_out < i_oe[0]


def test_bringup_reports_missing_usb_and_ethernet_as_skipped(monkeypatch, capsys):
    monkeypatch.setattr(pemu_board, "usb", None)
    monkeypatch.setattr(pemu_board, "eth", None)
    res = pemu_board.bringup(ModelLink())[None]
    assert res["USB"] is None and res["Ethernet"] is None
    assert res["UART loopback"] and res["record/replay"]
    out = capsys.readouterr().out
    assert "SKIPPED" in out and "ALL PASSED" not in out
