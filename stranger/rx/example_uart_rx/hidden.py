"""Receive-round hidden test for uart: the harness's example (UART is not in
the pool). Written by the organiser, not by an examiner session; it exists
to test the kit and to show the format (RECEIVE-PREREG.md, "The example").

One message is one byte, sent 8N1, LSB first, at 115,200 baud nominal. The
sender's baud rate is drawn once per signal within +-2 % (a common UART
clock tolerance; RS-232 itself gives no figure), each bit edge has up to
+-1 % of a bit of jitter, and the idle time between bytes is 0 to 3 bit
times beyond the stop bit.
"""

DECODER = "uart"
CHANNELS = {"rx": 16}            # ui_in[0]
OPTIONS = {"baudrate": 115200}
STACK = ()
ANNOTATION = "rx-data"
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12
BIT = 50e6 / 115200              # clocks per bit, nominal
TOL = 0.02
CORNERS = ["fast", "slow"]


def messages(rng):
    fixed = [0x00, 0xFF, 0x55, 0xAA]
    out = fixed + [rng.randrange(256) for _ in range(N_MESSAGES - len(fixed))]
    rng.shuffle(out)
    return out


def payload_bits(msg):
    return 8


def expected(msgs):
    return [f"{v:02X}" for v in msgs]


def stimulus(msgs, rng, corner=None):
    scale = {"fast": 1 - TOL, "slow": 1 + TOL}.get(corner)
    if scale is None:
        scale = 1 + rng.uniform(-TOL, TOL)
    bit = BIT * scale
    out = [1 << 16] * 2000
    t = float(len(out))

    def level(v, bits):
        nonlocal t
        jit = 0.0 if corner else rng.uniform(-0.01, 0.01) * bit
        t += bits * bit
        n = int(round(t + jit)) - len(out)
        out.extend([v << 16] * max(n, 1))

    for byte in msgs:
        level(0, 1)                                  # start bit
        for k in range(8):
            level(byte >> k & 1, 1)                  # data, LSB first
        gap = {"fast": 0.0, "slow": 3.0}.get(corner)
        level(1, 1 + (rng.uniform(0, 3) if gap is None else gap))   # stop bit and idle
    level(1, 20)
    return out
