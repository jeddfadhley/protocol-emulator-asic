"""sdcard_sd: PEMU as the SD-mode host (controller) on CMD + CLK.

Engine 0 runs sd_host.pasm: it clocks CLK (side-set), shifts 48-bit
command tokens out on CMD with the CRC7 made by the engine's CRC unit,
releases CMD, clocks the card's response in and pushes it to the host.
The host only feeds each command (index and argument, already in token
order) and the length of the response it expects.

The other side is a card model (SdCard, below) on the same CMD pin: it
listens on rising CLK edges, checks the token and its CRC7, and answers
on falling edges by pulling CMD low (the pin is pulled up when nobody
drives it), as an SD card does.

Commands are drawn from rng among those for which sigrok's decoder expects
a reply it can show without "error" annotations: CMD0 (no reply), CMD2,
CMD9, CMD10 (R2, 136 bits), CMD3 (R6), CMD7 (decoder expects R6; the card
sends the R1b token, same layout) and CMD8 (R7). Any R1 reply makes the
decoder emit `reg_status_*_error` annotations, which the judge counts as
errors, so commands answered with R1 (and so CMD55/ACMDs) are left out.

The checked annotation class is "field-arg": every command's argument
("Argument: 0x........"), and every reply's argument field ("Argument:
0x........" for R6/R7, "Argument" for R2).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

CMD = 0                        # uio[0]: bidirectional, pulled up when released
CLK = 8                        # uo_out[0]: side-set
DIV = 1                        # 2 clocks per tick
DECODER = "sdcard_sd"
CHANNELS = {"cmd": CMD, "clk": CLK}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "field-arg"

N_COMMANDS = 14
COMMANDS = [0, 2, 3, 7, 8, 9, 10]
R2_CMDS = (2, 9, 10)


def crc7(bits):
    c = 0
    for b in bits:
        fb = ((c >> 6) & 1) ^ b
        c = (c << 1) & 0x7F
        if fb:
            c ^= 0x09
    return c


def to_bits(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def token48(transmit, index, arg):
    head = [0, transmit] + to_bits(index, 6) + to_bits(arg, 32)
    return head + to_bits(crc7(head), 7) + [1]


def r2_token(reg120):
    body = to_bits(reg120, 120)
    return [0, 0] + [1] * 6 + body + to_bits(crc7(body), 7) + [1]


class SdCard:
    """A card on CMD: samples on rising CLK, drives (pulls low) after falling CLK.

    `plan` holds, per expected command, (index, arg, reply bits or None,
    idle clocks before the reply)."""

    def __init__(self, plan):
        self.plan = list(plan)
        self.prev_clk = 0
        self.state = "listen"
        self.bits = []
        self.reply = []
        self.wait = 0
        self.drive = 1
        self.errors = []

    def step(self, wires):
        clk, cmd = (wires >> CLK) & 1, (wires >> CMD) & 1
        rise, fall = clk and not self.prev_clk, self.prev_clk and not clk
        self.prev_clk = clk
        if rise:
            if self.state == "listen" and (self.bits or cmd == 0):
                self.bits.append(cmd)
                if len(self.bits) == 48:
                    self._command(self.bits)
                    self.bits = []
            elif self.state == "wait":
                self.wait -= 1
                if self.wait == 0:
                    self.state = "reply"
        if fall and self.state == "reply":
            if self.reply:
                self.drive = self.reply.pop(0)
            else:
                self.drive, self.state = 1, "listen"
        return 0 if self.drive else 1 << CMD

    def _command(self, bits):
        if not self.plan:
            self.errors.append("unexpected command")
            return
        index, arg, reply, delay = self.plan.pop(0)
        if bits != token48(1, index, arg):
            self.errors.append(f"CMD{index} arg {arg:08x}: bad token {bits}")
            return
        if reply:
            self.reply, self.wait, self.state = list(reply), delay, "wait"


def bits_to_words(bits):
    words = []
    for i in range(0, len(bits), 16):
        chunk = bits[i:i + 16]
        v = 0
        for b in chunk:
            v = v << 1 | b
        words.append(v)
    if len(bits) % 16 == 0:
        words.append(0)        # the firmware's final push of an empty ISR
    return words


async def scenario(b, rng):
    plan, want = [], []
    for _ in range(N_COMMANDS):
        index = rng.choice(COMMANDS)
        arg = rng.getrandbits(32)
        want.append(f"Argument: 0x{arg:08x}")
        if index == 0:
            reply = None
        elif index in R2_CMDS:
            reply = r2_token(rng.getrandbits(120))
            want.append("Argument")
        else:
            if index == 3:      # R6: new RCA and status bits
                rarg = rng.getrandbits(32)
            elif index == 7:    # R1b card status (the decoder parses it as R6)
                rarg = rng.getrandbits(32)
            else:               # CMD8 -> R7: echo the voltage and check pattern
                rarg = arg & 0xFFF
            reply = token48(0, index, rarg)
            want.append(f"Argument: 0x{rarg:08x}")
        plan.append((index, arg, reply, rng.randint(2, 8)))

    card = b.gpio(SdCard(plan))
    prog = assemble_file(os.path.join(HERE, "sd_host.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=CMD, out_count=1, set_base=CMD, set_count=1,
                       side_base=CLK, in_base=CMD, jmp_pin=CMD,
                       autopush=True, push_thresh=16,
                       crc_out=True, crc_poly=0x1200, crc_init=0)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << CMD)      # CMD idles high (released until a command)
    await b.start(1)
    await b.run(50)

    for index, arg, reply, _ in plan:
        rlen = 0 if reply is None else len(reply) - 1
        await b.send(0, [0x4000 | index << 8 | arg >> 24, (arg >> 8) & 0xFFFF,
                         (arg & 0xFF) << 8 | rlen])
        if reply is not None:
            words = bits_to_words(reply)
            got = await b.drain(0, len(words))
            if got != words:
                raise RuntimeError(f"CMD{index}: response read back as {got}, card sent {words}")
    await b.run_until(lambda: not card.plan, 200_000)   # commands still queued
    await b.run(8 * 12 + 100)               # the last command's 8 idle clocks
    if card.errors or card.plan:
        raise RuntimeError(f"card: {card.errors} {len(card.plan)} commands not seen")
    return want
