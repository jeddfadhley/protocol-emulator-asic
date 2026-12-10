"""STM8 SWIM, host side, on PEMU (stranger test, round 4).

swim_host.pasm (engine 0) drives the SWIM line open drain on pin 0: the
entry sequence, then waits for the target's synchronisation frame, then
sends write-on-the-fly (WOTF) transactions frame by frame (start bit, data
bits, parity), waiting for the target's ACK after each frame.

The target side (the STM8) is the SwimTarget device model below, attached to
the same wire: it answers the entry sequence with a synchronisation frame and
acknowledges every host frame whose start bit and parity are right (a
NACK otherwise). It is stimulus only: the host's bits and timing come from
the firmware.

The host feeds one word per frame: [15:12] = data bits - 1, then the data
bits MSB first. Parity is computed on chip (CRC unit as a 1-bit LFSR).
The decoder's "data-write" annotations must show every data byte."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 0                        # uio[0], open drain with pull-up
DIV = 5                        # 6 clocks per tick = one SWIM clock (8.33 MHz)
U = DIV + 1                    # clocks per SWIM clock
DECODER = "swim"
CHANNELS = {"swim": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "data-write"

WOTF = 0x2


class SwimTarget:
    """The STM8 end of the wire: a GPIO device that pulls the line low.

    - counts the entry sequence's long low pulses (lead-in + 8) and answers
      with a 128-clock synchronisation frame;
    - reads host frames (a low shorter than 11 SWIM clocks is a 1), follows
      the command / count / address / data structure, and after each frame
      sends ACK (2 clocks low) or NACK (20 clocks low) 24 clocks after the
      parity bit started."""

    def __init__(self, pin):
        self.pin = pin
        self.t = 0
        self.prev = 1
        self.fall = None
        self.low_until = -1        # we pull the line low while t < low_until
        self.pending = []          # (start, length) pulses to send
        self.entry_lows = 0
        self.synced = False
        self.bits = []
        self.frame_fall = None
        self.state = "CMD"
        self.count = 0
        self.frames = []           # (state, value, acked)
        self.errors = []

    def _frame_len(self):
        return 5 if self.state == "CMD" else 10

    def _bit(self, b, fall):
        if not self.bits:
            if b != 0:
                self.errors.append(f"start bit 1 at {fall}")
                return
        self.bits.append(b)
        if len(self.bits) < self._frame_len():
            return
        data, par = self.bits[1:-1], self.bits[-1]
        self.bits = []
        val = 0
        for d in data:
            val = val << 1 | d
        ok = par == (sum(data) & 1)
        self.frames.append((self.state, val, ok))
        self.pending.append((fall + 24 * U, (2 if ok else 20) * U))
        if not ok:
            self.errors.append(f"parity error at {fall}")
            return
        if self.state == "CMD":
            self.state = "N" if val in (1, 2) else "CMD"
        elif self.state == "N":
            self.count, self.state = val, "A1"
        elif self.state == "A1":
            self.state = "A2"
        elif self.state == "A2":
            self.state = "A3"
        elif self.state == "A3":
            self.state = "D"
        else:
            self.count -= 1
            if self.count == 0:
                self.state = "CMD"

    def step(self, wires):
        t = self.t
        v = (wires >> self.pin) & 1
        if t < self.low_until or t == self.low_until:
            # our own pulse (and its release clock): not the host's
            self.fall = None
        elif self.prev == 1 and v == 0:
            self.fall = t
        elif self.prev == 0 and v == 1 and self.fall is not None:
            low = t - self.fall
            if low > 2000:
                self.entry_lows += 1
                if self.entry_lows == 9 and not self.synced:
                    self.synced = True
                    self.pending.append((t + 40 * U, 128 * U))
            elif self.synced:
                self._bit(1 if low < 11 * U else 0, self.fall)
            self.fall = None
        self.prev = v
        if self.pending and self.pending[0][0] == t:
            s, n = self.pending.pop(0)
            self.low_until = s + n
        self.t += 1
        return (1 << self.pin) if t < self.low_until else 0


async def scenario(b, rng):
    target = b.gpio(SwimTarget(PIN))
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "swim_host.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       in_base=PIN, crc_out=True, crc_poly=0x8000)
    await b.setup(0, prog, 0, cfg)
    # PIN_OUT[0] and PIN_OE[0] are 0 from reset: the line floats high.
    await b.start(1)

    def frame(nbits, value):
        return ((nbits - 1) << 12) | (value << (12 - nbits))

    words, want, sent = [], [], []
    for _ in range(rng.randint(5, 8)):
        n = rng.randint(1, 8)
        addr = rng.randrange(1 << 24)
        data = [rng.randrange(256) for _ in range(n)]
        sent.append((n, addr, data))
        words.append(frame(3, WOTF))
        words.append(frame(8, n))
        words += [frame(8, (addr >> s) & 0xFF) for s in (16, 8, 0)]
        words += [frame(8, d) for d in data]
        want += ["0x%02x" % d for d in data]

    # The entry sequence takes ~6.5 ms (325k clocks); feed frames once the
    # target has answered it (the firmware itself waits for the sync frame).
    await b.run_until(lambda: target.synced, limit=1_000_000)
    await b.send(0, words)
    nframes = len(words)
    await b.run_until(lambda: len(target.frames) >= nframes, limit=2_000_000)
    await b.run(400 * U)                     # the last ACK, and the decoder's bit timeout
    expect = []
    for n, addr, data in sent:
        expect += [("CMD", WOTF, True), ("N", n, True)]
        expect += [(s, (addr >> k) & 0xFF, True) for s, k in (("A1", 16), ("A2", 8), ("A3", 0))]
        expect += [("D", d, True) for d in data]
    if target.errors or target.frames != expect:
        raise RuntimeError(f"target saw {target.frames[:12]} errors {target.errors[:5]}")
    return want
