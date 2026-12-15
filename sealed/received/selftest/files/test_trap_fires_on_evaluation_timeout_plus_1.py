"""A WAIT with timeout traps on evaluation TIMEOUT + 1, with no delay.

SPEC: isa.md 2.2 "On a stall tick where the counter equals TIMEOUT, the engine
      jumps to TRAP (relative address) with no delay, and sets the sticky
      TIMED_OUT status bit. The trap therefore fires on evaluation number
      TIMEOUT + 1."
CONFIDENCE: high
EXPECT: CLKDIV = 0 (one tick per clock), TIMEOUT = 10. `set pins, 1` (tick k),
        the WAIT is evaluated on ticks k+1 .. k+11 and traps on k+11, the trap
        handler's `set pins, 0` runs on tick k+12: the pin is high for exactly
        12 clocks. STATUS[12] (TIMED_OUT) reads 1 afterwards.
"""

PROG = """
.trap trapped
    set pins, 1
    wait 1 gpio 0 timeout       ; pin 0 is held low from outside: never true
    set pins, 1                 ; not reached
trapped:
    set pins, 0
hang:
    jmp hang
"""

E0, PIN = 0x40, 8
TIMEOUT = 10


async def test(bench):
    bench.set_inputs(0xFFFF & ~1)               # an external device pulls pin 0 low
    p = bench.assemble(PROG)
    await bench.load(0, p.code)
    await bench.write(E0 + 0x1, p.wrap_bottom << 4 | p.wrap_top << 10)
    await bench.write(E0 + 0x2, PIN << 4)       # SET_BASE = 8
    await bench.write(E0 + 0x3, 1 << 4)         # SET_COUNT = 1
    await bench.write(E0 + 0x5, TIMEOUT)
    await bench.write(E0 + 0x6, p.trap)         # TRAP (relative)
    rec = bench.record()
    await bench.start(1)
    await bench.wait_until(lambda: len(rec.edges(PIN)) >= 2, limit=5000)
    (t_rise, l1), (t_fall, l0) = rec.edges(PIN)[:2]
    assert (l1, l0) == (1, 0)
    assert t_fall - t_rise == TIMEOUT + 2, f"pin high for {t_fall - t_rise} clocks"
    status = await bench.read(E0 + 0xD)
    assert status >> 12 & 1, f"TIMED_OUT not set, STATUS = {status:#06x}"
