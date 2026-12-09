"""AM230x/DHTxx single-wire frames, sent by PEMU firmware.

Two engines share one open-drain line (pin 0, uio[0], pulled up when
released):
  engine 0 runs am230x_ctrl.pasm: the controller's start pulse (1.03 ms low);
  engine 1 runs am230x_sensor.pasm: the sensor's response (80 us low, 80 us
  high) and 40 data bits: humidity (16), temperature (16) and the checksum
  (8), which the firmware computes itself (sum of the four bytes mod 256).
The host only queues two words per reading for engine 1, then one request
word for engine 0. sigrok's am230x decoder must show the five bytes of every
frame in the "byte" annotations."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 0                        # uio[0], open drain
DIV = 99                       # 100 clocks = 2 us per tick at 50 MHz
FRAMES = 8
DECODER = "am230x"
CHANNELS = {"sda": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "byte"


async def scenario(b, rng):
    ctrl = assemble_file(os.path.join(HERE, "am230x_ctrl.pasm"))
    sensor = assemble_file(os.path.join(HERE, "am230x_sensor.pasm"))
    await b.setup(0, ctrl, 0, EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1,
                                           in_base=PIN, out_base=PIN))
    await b.setup(1, sensor, 0, EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1,
                                             in_base=PIN, out_base=PIN, in_right=True))
    await b.start(3)                        # PIN_OUT and PIN_OE stay 0: line released
    await b.run(2000)
    want = []
    for _ in range(FRAMES):
        hum, temp = rng.randrange(65536), rng.randrange(65536)
        data = [hum >> 8, hum & 255, temp >> 8, temp & 255]
        data.append(sum(data) & 255)
        want += ["Byte: %#04x" % v for v in data]
        await b.send(1, [hum, temp])        # the sensor's reading, queued first
        await b.send(0, [1])                # then the controller asks for it
    while ((await b.status(0)) >> 5) & 7:   # until the last request is taken
        await b.run(10_000)
    await b.run(300_000)                    # one frame is about 5.3 ms (265k clocks)
    return want
