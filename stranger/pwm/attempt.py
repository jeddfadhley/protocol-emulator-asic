"""PWM transmitter on PEMU, decoded by sigrok's "pwm" decoder.

Each message is one PWM period: a random high time and low time (in
clocks) drawn from rng. pwm_tx.pasm produces the waveform; the host only
puts the (high-2, low-6) tick counts in the packet RAM and starts the
engine's DMA channel so the TX FIFO never runs dry (no stall can stretch
a period). The decoder shows the duty cycle of every complete period as
'%f%%'.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR            # noqa: E402

PIN = 8                        # uo_out[0]
DECODER = "pwm"
CHANNELS = {"data": PIN}
OPTIONS = {"polarity": "active-high"}
SAMPLERATE = 50e6              # CLKDIV 0: one tick per clock = one sample
ANNOTATION = "duty-cycle"
N = 40                         # periods per run
HI_MIN, LO_MIN = 2, 6          # firmware's shortest high / low time (ticks)


def duty_text(high, low):
    # exactly the decoder's arithmetic
    period = high + low
    ratio = float(high / period)
    return '%f%%' % float(ratio * 100)


async def scenario(b, rng):
    periods = []
    for _ in range(N):
        high = rng.randrange(HI_MIN, 2000)
        low = rng.randrange(LO_MIN, 2000)
        periods.append((high, low))
    # One more rising edge is needed to close the last period; this extra
    # period is never complete, so the decoder reports nothing for it.
    words = []
    for high, low in periods + [(10, 10)]:
        words += [high - HI_MIN, low - LO_MIN]
    prog = assemble_file(os.path.join(HERE, "pwm_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=PIN, set_count=1)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, 1 << PIN)      # the line idles low
    await b.ram_write(0, words)
    await b.dma_wide(0, 0, len(words))
    await b.run(20)                         # DMA fills the TX FIFO
    await b.start(1)
    await b.run(sum(h + l for h, l in periods) + 200)
    return [duty_text(h, l) for h, l in periods]
