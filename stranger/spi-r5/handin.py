"""SPI controller (mode 0, MSB first, ~0.96 MHz SCK) on Chronium engine 0.

Pins: SCK = pin 8 (uo_out[0], side-set), MOSI = pin 9 (uo_out[1], OUT),
CS# = pin 10 (uo_out[2], SET). All bit timing is in spi_tx.pasm.

Host words per message (limit N + 4): the length field N-1, then the bytes
packed two per 16-bit word (first byte high), i.e. 1 + ceil(N/2) words.
"""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
SCK, MOSI, CS = 8, 9, 10
A_PIN_OUT, A_PIN_SET, A_PIN_CLR = 0x63, 0x66, 0x67
A_PC0 = 0x76
STALLED = 1 << 11

_prog = None


async def setup(bench):
    global _prog
    # Power-up level of CS#: pins 8-14 are always driven and reset to the
    # level of ui_in[7] (isa.md section 1, "reset strap"). Tie the strap
    # high for the reset, as the board would, so CS# is high from the first
    # clock. On the Python model bench this is one reset clock of the core
    # before anything is recorded; elsewhere the bench's own reset applies.
    core = getattr(bench, "core", None)
    if core is not None and getattr(bench, "cycles", 1) == 0 and hasattr(core, "reset"):
        core.reset(strap=1)
    # CS# high (already, with the strap), SCK low, MOSI low.
    await bench.write(A_PIN_SET, 1 << CS)
    await bench.write(A_PIN_CLR, (1 << SCK) | (1 << MOSI))
    _prog = assemble_file(os.path.join(HERE, "spi_tx.pasm"))
    cfg = EngineConfig(
        clkdiv=1,                       # 1 tick = 2 clocks (40 ns)
        out_base=MOSI, out_count=1,
        set_base=CS, set_count=1,
        side_base=SCK,
        autopull=True, pull_thresh=16,  # MSB first: shift left (out_right False)
    )
    await bench.setup(ENGINE, _prog, 0, cfg)
    await bench.start(1 << ENGINE)


def _words(msg):
    n = len(msg)
    words = [n - 1]
    for i in range(0, n, 2):
        hi = msg[i] & 0xFF
        lo = msg[i + 1] & 0xFF if i + 1 < n else 0
        words.append(hi << 8 | lo)
    return words


async def send(bench, msg):
    # bench.send polls STATUS (reads) and pushes a word only when the TX
    # FIFO has room; the firmware stalls with SCK low if a word is late.
    await bench.send(ENGINE, _words(msg))


async def finish(bench):
    # Done when the TX FIFO is empty and the engine is stalled on its first
    # instruction (waiting for the next length word), i.e. CS# is high again.
    for _ in range(1_000_000):
        st = await bench.status(ENGINE)
        if (st >> 5) & 7 == 0 and st & STALLED:
            pc = await bench.read(A_PC0, pop=False)
            if pc & 0x1FF == 0:
                return
        await bench.run(50)
    raise TimeoutError("SPI transfer never finished")
