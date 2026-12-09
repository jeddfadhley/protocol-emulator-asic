"""Assembler and disassembler tests."""

import random

import pytest

from pemu.asm import AsmError, assemble, disassemble


def one(src, side_set=""):
    return assemble((side_set + "\n" if side_set else "") + src).code[0]


@pytest.mark.parametrize("src, word", [
    ("jmp 5", 0x0005),
    ("jmp x--, 3", 0x0043),
    ("jmp !osre, 31", 0x00FF),
    ("wait 1 pin 2", 0x20A2),
    ("wait 0 gpio 15 timeout", 0x201F),
    ("wait 1 flag 7", 0x20C7),
    ("wait 1 edge 0 [3]", 0x23E0),
    ("in pins, 1", 0x4001),
    ("in null, 16", 0x4060),
    ("out pindirs, 8", 0x6088),
    ("out pc, 5", 0x60A5),
    ("push", 0x8020),
    ("push iffull noblock", 0x8040),
    ("pull ifempty", 0x80E0),
    ("pull noblock", 0x8080),
    ("mov x, ~y", 0xA02A),
    ("mov osr, ::crc", 0xA0F4),
    ("mov pins, time", 0xA005),
    ("nop", 0xA042),
    ("set pins, 31 [31]", 0xFF1F),
    ("set flag, 3", 0xE063),
    ("clr flag, 3", 0xE073),
    (".word 0xC123", 0xC123),
])
def test_encodings(src, word):
    assert one(src) == word


def test_side_set_and_delay_share_bits():
    assert one("nop side 1 [15]", ".side_set 1") == 0xA042 | (0x1F << 8)
    assert one("nop side 3 [7]", ".side_set 2") == 0xA042 | (0x1F << 8)
    with pytest.raises(AsmError):
        one("nop side 1 [16]", ".side_set 1")
    with pytest.raises(AsmError):
        one("nop", ".side_set 1")  # side value is mandatory


def test_labels_wrap_trap_defines():
    p = assemble("""
        .program t
        .define N 7
        .trap oops
        start:  set x, N
        .wrap_target
        loop:   jmp x--, loop
        .wrap
        oops:   jmp start
    """)
    assert p.name == "t"
    assert p.code == [0xE027, 0x0041, 0x0000]
    assert (p.wrap_bottom, p.wrap_top, p.trap) == (1, 1, 2)
    assert p.prog_reg(8) == 2 | 1 << 4 | 1 << 10
    with pytest.raises(ValueError):
        p.prog_reg(10)  # origins are multiples of 4


@pytest.mark.parametrize("target", [-1, 512])
def test_trap_out_of_range(target):
    with pytest.raises(AsmError, match=rf"line 3: .*\.trap.*0-511.*{target}"):
        assemble(f"; setup\nnop\n.trap {target}\n.trap 0")


def test_trap_symbols_report_directive_line():
    with pytest.raises(AsmError, match=r"line 2: .*\.trap.*0-511.*512"):
        assemble("nop\n.trap LIMIT\n.define LIMIT 512")
    with pytest.raises(AsmError, match=r"line 1: .*\.trap.*0-511.*512"):
        assemble(".trap end\n" + "nop\n" * 512 + "end:")
    with pytest.raises(AsmError, match=r"line 2: .*\.trap.*missing"):
        assemble("nop\n.trap missing")


@pytest.mark.parametrize("target", [0, 511])
def test_trap_boundaries(target):
    assert assemble(f".trap {target}").trap_reg() == target


def test_wrap_address_boundaries():
    source = ".trap last\n" + "nop\n" * 511 + ".wrap_target\nlast: nop\n.wrap\n"
    program = assemble(source)
    assert (program.wrap_bottom, program.wrap_top, program.trap) == (511, 511, 511)
    assert program.trap_reg() == 0x7fff
    with pytest.raises(AsmError, match=r"line 516: .*\.wrap_target.*0-511.*512"):
        assemble(source + ".wrap_target")


@pytest.mark.parametrize("directive, value", [
    ("side_set", -1), ("side_set", 4), ("word", -1), ("word", 65536),
])
def test_other_directive_overflows(directive, value):
    with pytest.raises(AsmError, match=rf"line 2: .*{directive}"):
        assemble(f"nop\n.{directive} {value}")


@pytest.mark.parametrize("bad", [
    "jmp 64", "in pins, 17", "in pins, 0", "set x, 32", "wait 2 pin 0",
    "wait 1 flag 8", "frob x", "jmp maybe, 1", "set flag, 9",
])
def test_errors(bad):
    with pytest.raises(AsmError):
        assemble(bad)


def test_too_long():
    assert len(assemble("nop\n" * 512)) == 512   # v5: 8 pages
    with pytest.raises(AsmError, match="line 513:"):
        assemble("nop\n" * 513)


def test_pages_and_ljmp():
    """v5 1b: jmp stays in its page; ljmp = page + jmp to anywhere."""
    src = "a: set x, 1\n" + "nop\n" * 70 + "b: jmp b\nljmp a\nljmp !x, b [1]\npage 7\n"
    p = assemble(src)
    assert p.code[71] == assemble("jmp 7").code[0]   # b is word 71 = page 1, word 7
    assert p.code[72:74] == [0xE0E0, 0x0000]          # page 0, jmp 0
    assert p.code[74:76] == [0xE0E1, 0x0127]          # page 1, jmp !x, 7 [1]
    assert disassemble(p.code[76]) == "page 7"
    with pytest.raises(AsmError, match="another page"):
        assemble("a: nop\n" + "nop\n" * 70 + "jmp a")
    with pytest.raises(AsmError):
        assemble("page 8")
    p = assemble("nop\n" * 70 + ".wrap_target\nnop\nnop\n.wrap\n.trap 3")
    assert p.trap_reg() == 3 | 1 << 9 | 1 << 12 and p.prog_reg(0) == 6 << 4 | 7 << 10


@pytest.mark.parametrize("side_count", [0, 1, 2, 3])
def test_disassemble_round_trip(side_count):
    rng = random.Random(side_count)
    hdr = f".side_set {side_count}\n" if side_count else ""
    for _ in range(3000):
        w = rng.randrange(1 << 16)
        text = disassemble(w, side_count)
        assert assemble(hdr + text).code == [w], text


def test_far_jump():
    """Targets 32-63 use opcode 6, which carries the target's top bit."""
    p = assemble("start: nop\n" + "nop\n" * 40 + "far: jmp start\njmp far\njmp x--, far")
    assert len(p) == 44
    assert p.code[41] == 0x0000                 # jmp 0: opcode 0
    assert p.code[42] == (6 << 13) | 41 - 32    # jmp 41: opcode 6
    assert p.code[43] == (6 << 13) | 2 << 5 | 9
    assert disassemble(p.code[43]) == "jmp x--, 41"
