"""An input change reaches the engines through a 2-flop synchronizer.

SPEC: isa.md 1 "Inputs pass through a 2-flop synchronizer, so engines see a pin
      change two clocks after it happens."; API.md timeline (the drive returned
      at clock T is on the pad from the middle of clock T).
CONFIDENCE: medium (the spec does not say exactly which evaluation "two clocks
      after" is; this test reads it as: an evaluation at clock T+2 sees it)
EXPECT: CLKDIV = 0. `wait 0 gpio 0` then `set pins, 1` (pin 8). Pin 0 is pulled
        low from clock T on. The WAIT completes on the evaluation at clock T+2,
        `set pins, 1` executes at clock T+3, so the pin samples high from
        clock T+3: latency 3.
"""

PROG = """
    wait 0 gpio 0
    set pins, 1
hang:
    jmp hang
"""

E0, PIN = 0x40, 8


async def test(bench):
    p = bench.assemble(PROG)
    await bench.load(0, p.code)
    await bench.write(E0 + 0x1, p.wrap_bottom << 4 | p.wrap_top << 10)
    await bench.write(E0 + 0x2, PIN << 4)
    await bench.write(E0 + 0x3, 1 << 4)
    await bench.start(1)
    await bench.clocks(20)
    assert not bench.pins >> PIN & 1, "pin rose before the input changed"
    T = bench.now + 10
    seen = []

    def drive(t, pins):
        if pins >> PIN & 1 and not seen:
            seen.append(t)
        return 0xFFFE if t >= T else 0xFFFF

    bench.on_clock(drive)
    await bench.wait_until(lambda: seen, limit=1000)
    assert seen[0] - T == 3, f"pin 8 rose {seen[0] - T} clocks after the input changed"
