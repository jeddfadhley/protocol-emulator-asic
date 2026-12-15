"""1-Wire link layer, controller side, on PEMU.

Firmware onewire_master.pasm (engine 0) drives the bus pin open-drain: reset
pulses, presence detection and write slots, at standard speed and, after an
Overdrive Skip/Match ROM command (0x3C/0x69) that follows a presence pulse,
at overdrive speed. The firmware decides the speed itself (it compares the
ROM command byte); the host only feeds "reset" and "byte" words.

The other side (the slave's presence pulse) is a device model on the same
wire, below. Expected texts: the decoder's "bit" annotations ("Bit: 0" /
"Bit: 1"), every byte LSB first."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 0                        # uio[0], open drain with pull-up
DIV = 24                       # 25 clocks per tick = 0.5 us at 50 MHz
CLK = 50_000_000
US = CLK // 1_000_000          # clocks per microsecond
DECODER = "onewire_link"
CHANNELS = {"owr": PIN}
OPTIONS = {"overdrive": "no"}
SAMPLERATE = 50e6
ANNOTATION = "bit"

ROM_COMMANDS = [0x33, 0x55, 0xCC, 0xF0, 0xEC, 0x3C, 0x69, 0xA5]


class PresenceSlave:
    """A 1-Wire slave that only answers resets: after a low of at least
    480 us ends, it waits 30 us and pulls the bus low for 120 us. `answers`
    says, reset by reset, whether a slave is there at all."""

    def __init__(self, pin, answers):
        self.pin, self.answers = pin, list(answers)
        self.low_for = 0
        self.t = 0
        self.pull_from = self.pull_to = -1
        self.prev = 1

    def step(self, wires):
        v = (wires >> self.pin) & 1
        mine = self.pull_from <= self.t < self.pull_to
        if v == 0 and not mine:
            self.low_for += 1
        if v == 1:
            if self.prev == 0 and self.low_for >= 480 * US:
                if self.answers and self.answers.pop(0):
                    self.pull_from = self.t + 30 * US
                    self.pull_to = self.pull_from + 120 * US
            self.low_for = 0
        self.prev = v
        self.t += 1
        # what it drives from the next clock on
        return (1 << self.pin) if self.pull_from <= self.t < self.pull_to else 0


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "onewire_master.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, jmp_pin=PIN, out_right=True)
    words, want, answers = [], [], []
    for _ in range(rng.randint(3, 5)):
        present = rng.random() < 0.85
        answers.append(present)
        words.append(1)                                   # reset
        n = rng.randint(1, 6)
        data = [rng.choice(ROM_COMMANDS) if rng.random() < 0.6 else rng.randrange(256)]
        data += [rng.randrange(256) for _ in range(n - 1)]
        for byte in data:
            words.append(byte << 1)
            want += [f"Bit: {(byte >> i) & 1}" for i in range(8)]
    b.gpio(PresenceSlave(PIN, answers))
    await b.setup(0, prog, 0, cfg)
    # PIN_OUT[PIN] = 0 (reset value) and PIN_OE[PIN] = 0: released, pulled up.
    await b.run(100 * US)
    await b.start(1)
    await b.send(0, words)
    await b.run(5 * 1300 * US)          # up to 4 words still queued, plus the last slot
    return want
