"""Pin the behaviours clarified in docs/isa.md, "Clarifications after an
outside review (2026-12-05)".

An independent reviewer wrote tests from the spec alone and listed places
where the text admits more than one reading. Each test here fixes the reading
the chip actually has (the model and the RTL agree clock for clock), so the
spec wording and the chip cannot drift apart again. Test names carry the
point number from that section.

Clock numbering: one `Chip.clock()` call is one rising clock edge. An input
level passed to a call is the level present at that edge.
"""

from pemu import EngineConfig, assemble, setup_writes
from pemu.model import (A_CTRL, A_DMA0, A_FLAG_CLR, A_FLAG_SET, A_FLAGS, A_ID, A_IMEM_SEL,
                        A_PIN_CLR, A_PIN_IN, A_PIN_LATE, A_PIN_OE, A_PIN_OUT, A_PIN_SET,
                        A_RAM_ADDR, A_RAM_DATA, A_VERSION, R_CRC, R_FIFO, R_ISR, R_OSR, R_PROG, R_STATUS,
                        R_TIME, R_TRAP,
                        R_X, R_Y, Core, dma_word, engine_base)

EN0, EN1 = 1, 2
RESTART0, RESTART1, STEP0, STEP1, FLUSH0 = 1 << 4, 1 << 5, 1 << 6, 1 << 7, 1 << 8
STALLED, TIMED_OUT, RX_OVERFLOW = 1 << 11, 1 << 12, 1 << 13


class Chip:
    """The model, one rising edge per clock() call, with a fixed input drive."""

    def __init__(self):
        self.c = Core()
        self.edge = 0
        self.ui = 0
        self.uio = 0

    def clock(self, **bus):
        r = self.c.clock(ui_in=self.ui, uio_in=self.uio, **bus)
        self.edge += 1
        return r

    def run(self, n):
        for _ in range(n):
            self.clock()

    def write(self, addr, value):
        self.clock(we=True, addr=addr, wdata=value)

    def read(self, addr):
        return self.c.read(addr)  # side-effect free for every non-FIFO register

    def setup(self, engine, source, **cfg):
        prog = assemble(source)
        for a, v in setup_writes(engine, prog, 0, EngineConfig(**cfg)):
            self.write(a, v)
        return prog

    def reg(self, engine, off):
        return self.read(engine_base(engine) + off)

    def wreg(self, engine, off, value):
        self.write(engine_base(engine) + off, value)

    def eng(self, i):
        return self.c.engines[i]


# 1. Input synchronizer -------------------------------------------------------

def test_01_input_level_is_seen_by_the_instruction_two_edges_later():
    ch = Chip()
    ch.setup(0, "wait 1 gpio 0\nset pins, 1\n", set_base=8, set_count=1)
    ch.write(A_CTRL, EN0 | RESTART0)
    ch.run(6)
    assert ch.eng(0).pc == 0 and ch.eng(0).stalled
    k = ch.edge          # the next clock() call is rising edge k
    ch.uio = 1           # pin 0 is high at edge k (and after)
    ch.clock()           # edge k: first flop captures it
    ch.clock()           # edge k+1: second flop
    assert ch.read(A_PIN_IN) & 1, "PIN_IN shows the level after edge k+1"
    assert ch.eng(0).pc == 0, "no instruction has seen it yet"
    ch.clock()           # edge k+2: the WAIT is evaluated with the new level
    assert ch.eng(0).pc == 1, "the WAIT completes at edge k+2"
    assert not ch.read(A_PIN_OUT) >> 8 & 1
    ch.clock()           # edge k+3: the next instruction drives the pin
    assert ch.read(A_PIN_OUT) >> 8 & 1
    assert ch.edge == k + 4


def test_01_loopback_has_no_synchronizer_delay():
    ch = Chip()
    ch.setup(0, "wait 1 gpio 9\nset pins, 1\n", set_base=10, set_count=1)
    ch.write(A_CTRL, EN0 | RESTART0 | 4)
    ch.run(4)
    ch.write(A_PIN_OUT, 1 << 9)   # host drives pin 9 at this edge
    ch.clock()                    # the very next evaluation sees it
    assert ch.eng(0).pc == 1


# 2. Restart, enable and the clock divider ------------------------------------

def _first_ticks(clkdiv, ctrl_value, n=12):
    ch = Chip()
    ch.setup(0, "nop", clkdiv=clkdiv)
    ch.run(3)
    ch.write(A_CTRL, ctrl_value)     # edge w
    ticks, last = [], ch.eng(0).time
    for k in range(1, n + 1):        # edge w + k
        ch.clock()
        if ch.eng(0).time != last:
            ticks.append(k)
        last = ch.eng(0).time
    return ticks


def test_02_restart_clock_and_instruction_refill_precede_first_tick():
    # The restart acts at edge w+1 (no tick there); ticks then fall at
    # w+1 + max(2, N+1), then every N+1 clocks: the first word must refill.
    assert _first_ticks(0, EN0 | RESTART0)[:3] == [3, 4, 5]
    assert _first_ticks(2, EN0 | RESTART0)[:3] == [4, 7, 10]


def test_02_enable_without_restart_first_tick_n_clocks_after_it_takes_effect():
    # EN takes effect at edge w+1; the divider was held at 0 while disabled
    assert _first_ticks(0, EN0)[:3] == [1, 2, 3]
    assert _first_ticks(2, EN0)[:3] == [3, 6, 9]


def test_02_engines_restarted_by_one_write_tick_together():
    ch = Chip()
    for e in (0, 1):
        ch.setup(e, "nop", clkdiv=3)
    ch.write(A_CTRL, EN0)            # engine 0 runs a while first, out of phase
    ch.run(5)
    ch.write(A_CTRL, EN0 | EN1 | RESTART0 | RESTART1)
    for _ in range(20):
        ch.clock()
        assert ch.eng(0).time == ch.eng(1).time


def test_live_imem_write_reloads_both_vectors_and_issues_replacement_on_w_plus_5():
    ch = Chip()
    initial = ch.setup(0, "set x, 1")
    ch.setup(1, "nop")
    ch.write(A_IMEM_SEL, 1)
    ch.write(A_CTRL, EN0 | EN1)
    ch.run(4)
    e, other = ch.eng(0), ch.eng(1)
    now, other_now = e.time, other.time
    replacement, = assemble("set x, 2").code
    ch.write(0, replacement)  # W: the old word still retires.
    assert (e.time, e.x) == (now + 1, 1)
    assert e.trap_iq == e.bottom_iq == initial.code[0]
    for offset in range(1, 5):
        ch.clock()
        assert (e.time, e.x) == (now + 1, 1)
        assert other.time == other_now + 1 + offset
    assert e.trap_iq == e.bottom_iq == e.iq == replacement
    ch.clock()
    assert (e.time, e.x) == (now + 2, 2)


def test_live_fetch_configuration_resumes_on_w_plus_4():
    for register in (R_PROG, R_TRAP):
        ch = Chip()
        ch.setup(0, "set x, 1")
        replacement, = assemble("set x, 2").code
        ch.write(4, replacement)
        ch.run(5)
        ch.write(A_CTRL, EN0)
        ch.run(2)
        e = ch.eng(0)
        now = e.time
        # Set ORIGIN to 4 for all fetches or move just the trap vector to 4.
        ch.wreg(0, register, 1 if register == R_PROG else 4)
        assert (e.time, e.x) == (now + 1, 1)
        for _ in range(3):
            ch.clock()
            assert (e.time, e.x) == (now + 1, 1)
        assert e.trap_iq == replacement
        ch.clock()
        assert (e.time, e.x) == (now + 2, 2 if register == R_PROG else 1)


# 3. What restart keeps ------------------------------------------------------

def test_03_restart_keeps_fifos_and_sticky_bits_and_zeroes_isr_osr():
    ch = Chip()
    ch.setup(0, "in x, 3\npush noblock\nmov osr, x\nwait 1 gpio 0 timeout\n",
             timeout=0, x=0x1234)
    ch.wreg(0, R_FIFO, 0xAAAA)                       # TX: one word
    ch.eng(0).rxf = [1, 2, 3, 4]                     # RX: full
    for _ in range(4):   # in; push (dropped, RX_OVERFLOW); mov osr; wait traps
        ch.write(A_CTRL, STEP0)
        ch.clock()
    st = ch.reg(0, R_STATUS)
    assert st & RX_OVERFLOW and st & TIMED_OUT and st & STALLED
    assert ch.reg(0, R_OSR) == 0x1234
    ch.write(A_CTRL, RESTART0)
    ch.clock()
    st = ch.reg(0, R_STATUS)
    assert (st >> 5 & 7, st >> 8 & 7) == (1, 4), "FIFO contents kept"
    assert st & RX_OVERFLOW and st & TIMED_OUT, "sticky bits kept"
    assert not st & STALLED, "STALLED cleared"
    assert ch.reg(0, R_ISR) == 0 and ch.reg(0, R_OSR) == 0
    assert ch.eng(0).osr_cnt == 16 and ch.eng(0).isr_cnt == 0
    assert ch.reg(0, R_X) == 0x1234


def test_03_reset_values_of_read_only_engine_registers():
    ch = Chip()
    for e in (0, 1):
        assert ch.reg(e, R_ISR) == 0 and ch.reg(e, R_OSR) == 0
        assert ch.reg(e, R_STATUS) == 0 and ch.reg(e, R_TIME) == 0
        assert ch.eng(e).osr_cnt == 16


# 4. Step --------------------------------------------------------------------

def test_04_step_ignores_clkdiv_and_holds_the_divider():
    ch = Chip()
    ch.setup(0, "nop", clkdiv=5)
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.eng(0).time == 1, "one step, one tick, whatever CLKDIV is"
    ch.run(10)
    assert ch.eng(0).time == 1


def test_04_step_on_an_enabled_engine_does_nothing():
    ch = Chip()
    ch.setup(0, "nop", clkdiv=99)
    ch.write(A_CTRL, EN0 | RESTART0)
    ch.run(5)
    ch.write(A_CTRL, EN0 | STEP0)
    ch.run(5)
    assert ch.eng(0).time == 0


def test_04_restart_wins_over_step_in_the_same_write():
    ch = Chip()
    ch.setup(0, "set x, 7\nset x, 9\n")
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.eng(0).pc == 1
    ch.write(A_CTRL, STEP0 | RESTART0)
    ch.clock()
    assert ch.eng(0).pc == 0 and ch.eng(0).time == 0 and ch.eng(0).x == 7


def test_04_step_and_flush_together_step_runs_then_fifos_empty():
    ch = Chip()
    ch.setup(0, "pull noblock\n")
    ch.wreg(0, R_FIFO, 0x1111)
    ch.wreg(0, R_FIFO, 0x2222)
    ch.write(A_CTRL, STEP0 | FLUSH0)
    ch.clock()
    assert ch.reg(0, R_OSR) == 0x1111, "the step's pull took the first word"
    assert ch.reg(0, R_STATUS) >> 5 & 7 == 0, "flush emptied the rest"


# 5. Relative input indexes wrap ---------------------------------------------

def test_05_wait_pin_and_edge_index_wrap_mod_16():
    for src in ("wait 1 pin 1", "wait 1 edge 1", "wait any edge 1"):
        ch = Chip()
        ch.setup(0, f"{src}\nset x, 1\n", in_base=15)
        ch.write(A_CTRL, EN0 | RESTART0)
        ch.run(6)
        assert ch.eng(0).x == 0, src
        ch.uio = 1                     # pin (15 + 1) mod 16 = 0
        ch.run(4)
        assert ch.eng(0).x == 1, src


# 6. Differential pairs ------------------------------------------------------

def test_06_diff_pair_of_pin_15_is_pin_0():
    ch = Chip()
    ch.setup(0, "set pins, 1\nset pins, 0\n", set_base=15, set_count=1, out_base=15, diff=True)
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.read(A_PIN_OUT) & 0x8001 == 0x8000
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.read(A_PIN_OUT) & 0x8001 == 0x0001


def test_06_mirror_is_applied_after_side_set_and_beats_a_write_to_the_pair():
    # side-set writes OUT_BASE+1 (pin 5), the instruction writes OUT_BASE
    # (pin 4): the mirror of pin 4 replaces the side-set on pin 5.
    ch = Chip()
    ch.setup(0, ".side_set 1\nset pins, 1 side 1\nset pins, 0 side 0\n",
             set_base=4, set_count=1, out_base=4, side_base=5, diff=True)
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.read(A_PIN_OUT) >> 4 & 3 == 0b01
    # side-set itself on OUT_BASE wins over the instruction, then is mirrored
    ch2 = Chip()
    ch2.setup(0, ".side_set 1\nset pins, 0 side 1\n",
              set_base=4, set_count=1, out_base=4, side_base=4, diff=True)
    ch2.write(A_CTRL, STEP0)
    ch2.clock()
    assert ch2.read(A_PIN_OUT) >> 4 & 3 == 0b01


def test_06_host_and_other_engine_can_still_write_the_pair_pin():
    ch = Chip()
    ch.setup(0, "set pins, 1\n", set_base=4, set_count=1, out_base=4, diff=True)
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.read(A_PIN_OUT) >> 4 & 3 == 0b01
    ch.write(A_PIN_SET, 1 << 5)
    assert ch.read(A_PIN_OUT) >> 4 & 3 == 0b11, "the pair is only kept by engine writes"


# 7. Late flag ---------------------------------------------------------------

def _late_pins():
    ch = Chip()
    ch.setup(0, "mov pins, x late\nset pins, 3\nmov pins, x late\n",
             out_base=0, out_count=4, set_base=0, set_count=2, x=0b1111)
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.read(A_PIN_LATE) == 0b1111
    return ch


def test_07_late_flag_is_cleared_per_written_pin_even_with_the_same_value():
    ch = _late_pins()
    ch.write(A_CTRL, STEP0)   # set pins, 3: same values on pins 0-1
    ch.clock()
    assert ch.read(A_PIN_LATE) == 0b1100
    assert ch.read(A_PIN_OUT) & 15 == 0b1111


def test_07_pin_set_and_clr_clear_only_masked_pins_pin_out_clears_all():
    ch = _late_pins()
    ch.write(A_PIN_SET, 0b0001)
    assert ch.read(A_PIN_LATE) == 0b1110
    ch.write(A_PIN_CLR, 0b0100)
    assert ch.read(A_PIN_LATE) == 0b1010
    ch.write(A_PIN_OUT, ch.read(A_PIN_OUT))
    assert ch.read(A_PIN_LATE) == 0


def test_07_direction_writes_do_not_touch_the_late_flag():
    ch = _late_pins()
    ch.write(A_PIN_OE, 0xFFFF)
    assert ch.read(A_PIN_LATE) == 0b1111


def test_07_the_last_writer_of_a_pin_decides_its_late_flag():
    # engine 0 writes pin 0 late, engine 1 writes it (not late) in the same
    # clock: engine 1 wins the value and the flag.
    ch = Chip()
    ch.setup(0, "mov pins, x late\n", out_base=0, out_count=1, x=1)
    ch.setup(1, "set pins, 0\n", set_base=0, set_count=1)
    ch.write(A_CTRL, STEP0 | STEP1)
    ch.clock()
    assert ch.read(A_PIN_LATE) & 1 == 0 and ch.read(A_PIN_OUT) & 1 == 0


# 8. DMA and a host write to DMAn in the same clock ---------------------------

def test_08_host_dma_write_in_a_transfer_clock_keeps_the_transfer():
    ch = Chip()
    ch.write(A_RAM_ADDR, 0)
    ch.c.ram[0], ch.c.ram[1] = 0xAAAA, 0xBBBB
    ch.write(A_DMA0, dma_word(0, 1, rx=False))       # moves word 0 on the next clock
    # the transfer of word 0 happens at the same edge as this host write
    ch.write(A_DMA0, dma_word(1, 1, rx=False))
    # The SRAM response register separates issue from FIFO arrival by two clocks.
    assert ch.eng(0).txf == []
    assert ch.read(A_DMA0) == dma_word(1, 1, rx=False), "the host value replaced the update"
    ch.clock()
    assert ch.eng(0).txf == []
    ch.clock()
    assert ch.eng(0).txf == [0xAAAA], "the word still moved"
    ch.clock()
    assert ch.eng(0).txf == [0xAAAA, 0xBBBB]
    assert ch.read(A_DMA0) == dma_word(2, 0, rx=False)


def test_packet_host_response_held_during_back_to_back_dma():
    ch = Chip()
    ch.c.ram[:4] = [0xAAAA, 0xBBBB, 0xCCCC, 0xDDDD]
    ch.write(A_DMA0, dma_word(1, 3, rx=False))
    ch.clock(pre=True, addr=A_RAM_DATA)   # host wins over DMA
    assert ch.read(A_DMA0) == dma_word(1, 3, rx=False)
    ch.clock()                            # first DMA grant; host response captured
    assert ch.read(A_RAM_DATA) == 0xAAAA
    ch.run(4)                             # all three responses land
    assert ch.eng(0).txf == [0xBBBB, 0xCCCC, 0xDDDD]
    assert ch.clock(re=True, addr=A_RAM_DATA) == 0xAAAA
    assert ch.read(A_RAM_ADDR) == 0       # load is speculative until commit
    ch.clock(rc=True, addr=A_RAM_DATA)
    assert ch.read(A_RAM_ADDR) == 1


def test_packet_dma_reserves_last_tx_slot_against_host_push():
    ch = Chip()
    for v in range(3):
        ch.wreg(0, R_FIFO, v)
    ch.c.ram[0] = 0xDADA
    ch.write(A_DMA0, dma_word(0, 1, rx=False))
    ch.clock()                            # issue reserves the fourth slot
    ch.wreg(0, R_FIFO, 0xFFFF)           # blocked one clock BEFORE landing
    assert ch.eng(0).tx_ovf and ch.eng(0).txf == [0, 1, 2]
    ch.clock()
    assert ch.eng(0).txf == [0, 1, 2, 0xDADA]


def test_packet_mac_tail_and_abort_boundaries():
    from pemu.model import Mac, MAC_BIAS, MAC_RUN, MAC_RD, MAC_INC
    m = Mac()
    ram = [3, 4, 5, 0xFFFF]
    for cmd, operand, busy in ((MAC_BIAS, 1, 2), (MAC_BIAS, 0, 4),
                               (MAC_RUN, 0, 4), (MAC_RUN, 1, 6),
                               (MAC_RD, 2, 3), (MAC_INC, 0, 4), (MAC_INC, 3, 4)):
        m.step(True, ram, (cmd, operand))
        for _ in range(busy):
            assert m.busy
            m.step(True, ram)
        assert not m.busy
    assert m.acc == (4 << 16) + 3 + 5 * 3
    assert m.rdq == 5 and ram == [4, 4, 5, 0xFFFF]

    # Abort between request and execution: a stale tag cannot update RDQ.
    m.step(True, ram, (MAC_RD, 0))
    m.step(True, ram)
    m.step(True, ram, ctrl=4)
    m.step(True, ram)
    assert m.rdq == 5 and not m.busy

    # Abort exactly at retirement: this response still updates RDQ.
    m.step(True, ram, (MAC_RD, 0))
    m.step(True, ram)
    m.step(True, ram)
    m.step(True, ram, ctrl=4)
    assert m.rdq == 4 and not m.busy


# 9. Shift counts and narrow values ------------------------------------------

def test_09_isr_count_saturates_and_isr_keeps_the_newest_bits():
    ch = Chip()
    ch.setup(0, "in x, 16\nin y, 4\npush iffull noblock\n", x=0x1234, y=0xF)
    for _ in range(2):
        ch.write(A_CTRL, STEP0)
        ch.clock()
    assert ch.eng(0).isr_cnt == 16
    assert ch.reg(0, R_ISR) == 0x234F
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.eng(0).rxf == [0x234F], "push iffull sees a full ISR"


def test_09_out_from_an_empty_osr_gives_zeros_and_count_stays_16():
    ch = Chip()
    ch.setup(0, "mov osr, x\nout y, 16\nout y, 4\n", x=0xBEEF, y=0x5555)
    for _ in range(3):
        ch.write(A_CTRL, STEP0)
        ch.clock()
    assert ch.reg(0, R_Y) == 0 and ch.eng(0).osr_cnt == 16


def test_09_narrow_values_keep_bit_order_and_are_zero_extended():
    ch = Chip()
    ch.setup(0, "in x, 4\nmov osr, x\nout y, 4\n", x=0xABCD, y=0xFFFF, in_right=True)
    for _ in range(3):
        ch.write(A_CTRL, STEP0)
        ch.clock()
    assert ch.reg(0, R_ISR) == 0xD000, "low 4 bits of X, in order, at the top"
    assert ch.reg(0, R_Y) == 0x000A, "OUT to Y: the 4 bits, zero-extended"


# 10. A stalled instruction changes nothing -----------------------------------

def test_10_stalled_autopush_in_changes_neither_isr_nor_crc():
    ch = Chip()
    ch.setup(0, ".side_set 1\nin x, 1 side 1\n", side_base=6, x=1,
             autopush=True, push_thresh=1, crc_in=True, crc_poly=0x1021, crc_init=0xFFFF)
    ch.wreg(0, 0x8, 0xFFFF)  # CRC
    ch.eng(0).rxf = [1, 2, 3, 4]
    for _ in range(5):
        ch.write(A_CTRL, STEP0)
        ch.clock()
        assert ch.eng(0).stalled
        assert ch.reg(0, R_ISR) == 0 and ch.eng(0).isr_cnt == 0
        assert ch.reg(0, R_CRC) == 0xFFFF
        assert ch.read(A_PIN_OUT) >> 6 & 1, "side-set is still driven"
    ch.eng(0).rxf = [1, 2, 3]
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.eng(0).rxf == [1, 2, 3, 1] and ch.reg(0, R_CRC) != 0xFFFF


# 11. STALLED and the sticky bits ---------------------------------------------

def test_11_stalled_reflects_the_last_tick():
    ch = Chip()
    ch.setup(0, "wait 1 gpio 0 timeout\nnop [2]\n", timeout=1)
    ch.write(A_CTRL, STEP0)
    ch.clock()
    assert ch.reg(0, R_STATUS) & STALLED, "a stalled evaluation sets it"
    ch.run(5)
    assert ch.reg(0, R_STATUS) & STALLED, "held while the engine does not tick"
    ch.write(A_CTRL, STEP0)
    ch.clock()                                     # second evaluation: traps
    st = ch.reg(0, R_STATUS)
    assert st & TIMED_OUT and st & STALLED and ch.eng(0).pc == 0, "a trap tick also reads as stalled"
    ch.uio = 1
    ch.run(2)
    for _ in range(2):                             # complete the wait, then nop
        ch.write(A_CTRL, STEP0)
        ch.clock()
    assert not ch.reg(0, R_STATUS) & STALLED
    ch.write(A_CTRL, STEP0)                        # a delay tick
    ch.clock()
    assert not ch.reg(0, R_STATUS) & STALLED


def test_11_clearing_a_sticky_bit_in_the_clock_it_is_raised_loses_it():
    ch = Chip()
    ch.setup(0, "wait 1 gpio 0 timeout\n", timeout=0)
    ch.write(A_CTRL, STEP0)                        # the step happens next clock
    ch.wreg(0, R_STATUS, TIMED_OUT)                # ... the same clock as this
    assert ch.eng(0).pc == 0 and ch.eng(0).stalled, "the trap happened"
    # v4: the clear won and the event was lost; v5 (isa.md, STATUS): the
    # new event wins
    assert ch.reg(0, R_STATUS) & TIMED_OUT, "v5: the event won"


# 12. Event flags: engines read the flags from before the clock ---------------

def test_12_engine_1_does_not_see_engine_0s_flag_in_the_same_tick():
    ch = Chip()
    ch.setup(0, "set flag, 0\n")
    ch.setup(1, "skip flag 0\nset x, 1\nset y, 1\n")
    ch.write(A_CTRL, STEP0 | STEP1)
    ch.clock()
    assert ch.read(A_FLAGS) & 1
    assert ch.eng(1).annul == 0, "skip saw the flag as it was before this clock"


def test_12_host_flag_write_applies_after_both_engines():
    ch = Chip()
    ch.setup(0, "set flag, 0\n")
    ch.setup(1, "wait 1 flag 1\n")
    ch.write(A_FLAGS, 0b10)
    ch.write(A_CTRL, STEP0 | STEP1)
    ch.write(A_FLAG_CLR, 0b01)       # same clock as both engines' tick
    assert ch.eng(1).stalled == 0, "the wait completed (and cleared flag 1)"
    assert ch.read(A_FLAGS) == 0, "engine 0's set lost to the host clear"
    ch2 = Chip()
    ch2.setup(1, "wait 1 flag 1\n")
    ch2.write(A_FLAGS, 0b10)
    ch2.write(A_CTRL, STEP1)
    ch2.write(A_FLAG_SET, 0b10)      # host sets the flag the wait clears
    assert ch2.eng(1).stalled == 0 and ch2.read(A_FLAGS) == 0b10


# 13. Host reads of registers with no read value ------------------------------

def test_13_write_only_and_unused_addresses_read_0_ctrl_reads_only_its_levels():
    ch = Chip()
    ch.write(A_PIN_OUT, 0xFFFF)
    ch.write(A_FLAGS, 0xFF)
    for a in [0x00, 0x3F, A_PIN_SET, A_PIN_CLR, A_FLAG_SET, A_FLAG_CLR] + [0x7E, 0x7F]:  # v5 uses 0x71-0x7D
        assert ch.read(a) == 0, hex(a)
    ch.write(A_CTRL, 0x3FF)
    assert ch.read(A_CTRL) == 7
    assert ch.read(A_ID) == 0x5045 and ch.read(A_VERSION) == 5 and ch.read(A_IMEM_SEL) == 3


def test_13_writes_to_read_only_registers_are_ignored():
    ch = Chip()
    for off in (R_ISR, R_OSR, R_TIME):
        ch.wreg(0, off, 0x1234)
        assert ch.reg(0, off) == 0
    ch.write(A_PIN_IN, 0xFFFF)
    ch.write(A_ID, 0)
    assert ch.read(A_PIN_IN) == 0 and ch.read(A_ID) == 0x5045


# 14. Cancelled instructions, WAKE, reserved encodings -------------------------

def _run_steps(ch, n):
    for _ in range(n):
        ch.write(A_CTRL, STEP0)
        ch.clock()


def test_14_a_cancelled_wake_arms_nothing():
    ch = Chip()
    ch.setup(0, "skip x==y\nwake txdata\nwait 1 gpio 0\n")
    ch.wreg(0, R_FIFO, 1)
    _run_steps(ch, 4)
    assert ch.eng(0).pc == 2 and ch.eng(0).stalled, "the wait ignores TX data"


def test_14_a_wake_followed_by_skip_is_dropped_by_the_skip():
    ch = Chip()
    ch.setup(0, "wake txdata\nskip x!=y\nwait 1 gpio 0\n")
    ch.wreg(0, R_FIFO, 1)
    _run_steps(ch, 4)
    assert ch.eng(0).pc == 2 and ch.eng(0).stalled


def test_14_a_cancelled_wait_drops_nothing_it_does_not_have():
    # wake armed for the WAIT, but the WAIT is cancelled: it completes as a
    # no-op and the armed condition is dropped with it.
    ch = Chip()
    ch.setup(0, "skip x==y\nwait 1 gpio 0\nwait 1 gpio 0\n")
    _run_steps(ch, 3)
    assert ch.eng(0).pc == 2 and ch.eng(0).stalled and ch.eng(0).wake == 0


def test_14_a_cancelled_skip_cancels_nothing():
    ch = Chip()
    ch.setup(0, "skip x==y\nskip x==y\nset x, 5\n")
    _run_steps(ch, 3)
    assert ch.eng(0).x == 5


def test_14_cancelled_jmp_x_dec_and_blocking_pull_do_nothing():
    ch = Chip()
    ch.setup(0, "skip x!=y\njmp x--, 0\nskip x!=y\npull block\nset y, 1\n", x=3, y=0)
    _run_steps(ch, 5)
    assert ch.eng(0).x == 3 and ch.eng(0).y == 1


def test_14_reserved_encodings():
    # MOV op 3 to CRC (no "late"/"add" meaning) acts as plain mov;
    # SET destination 7 does nothing; OUT destination 7 discards but shifts.
    ch = Chip()
    ch.setup(0, ".word 0xA079\n.word 0xE0FF\nmov osr, x\n.word 0x60E4\n", x=0xC3A5)
    _run_steps(ch, 4)
    # 0xA079 = MOV dst CRC, op 3, src X: v4 a plain move; v5 `mov crc, crc
    # swap` (the CRC's halves exchanged: the low half H is 0 here)
    assert ch.reg(0, R_CRC) == 0
    assert ch.reg(0, R_OSR) == 0x3A50 and ch.eng(0).osr_cnt == 4
