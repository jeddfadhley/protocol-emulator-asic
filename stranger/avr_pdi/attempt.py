"""AVR PDI programmer on PEMU.

Engine 0 runs pdi_tx.pasm: it clocks PDI_CLK and sends every byte as a
synchronous UART frame (start, 8 data LSB first, even parity computed on
chip, stop, one idle bit). The host only pushes bytes. For read
instructions (LDS, LD, LDCS) the host pushes "receive slot" words (bit 15
set): the firmware releases PDI_DATA and keeps clocking, and a scripted
device model below drives the reply frames on the shared DATA wire.

Messages: a random sequence of PDI instructions (all eight opcodes) with
random operands, widths and reply data from rng. Expected texts are the
decoder's "cmd-data" annotations (one per instruction)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET, A_PIN_OE  # noqa: E402

DATA = 0                      # uio[0]: half duplex, pulled up when released
CLK = 8                       # uo_out[0]: PDI_CLK (RESET pin)
DIV = 1
DECODER = "avr_pdi"
CHANNELS = {"reset": CLK, "data": DATA}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "cmd-data"

FRAME_CLOCKS = 12             # falling CLK edges per frame / receive slot
RX = 0x8000

PTR_NICE = ['*(ptr)', '*(ptr++)', 'ptr', 'ptr++ (rsv)']
CS_NAME = {0: 'status', 1: 'reset', 2: 'ctrl'}


def frame_bits(byte):
    par = bin(byte).count("1") & 1
    return [0] + [(byte >> i) & 1 for i in range(8)] + [par, 1, 1]


class PdiDevice:
    """The target's side of PDI_DATA, scripted: in frame slot k (counted in
    falling CLK edges, 12 per slot) it sends reply[k]. Changes DATA right
    after a falling edge, like the target does."""

    def __init__(self, replies):
        self.replies = replies          # slot index -> byte
        self.prev_clk = 1
        self.falls = 0
        self.low = 0

    def step(self, wires):
        clk = (wires >> CLK) & 1
        if self.prev_clk == 1 and clk == 0:
            n = self.falls
            self.falls += 1
            k, p = divmod(n, FRAME_CLOCKS)
            self.low = 0
            if k in self.replies and frame_bits(self.replies[k])[p] == 0:
                self.low = 1 << DATA
        self.prev_clk = clk
        return self.low


def le_hex(value, width):
    return "0x" + "".join(f"{b:02x}" for b in reversed(value.to_bytes(width, "little")))


def make_session(rng, n):
    """Returns (words for the engine, device replies by slot, expected texts)."""
    words, replies, want = [], {}, []

    def tx(*bs):
        words.extend(bs)

    def rx(width):
        val = rng.getrandbits(8 * width)
        for b in val.to_bytes(width, "little"):
            replies[len(words)] = b
            words.append(RX)
        return le_hex(val, width)

    def tx_val(width):
        val = rng.getrandbits(8 * width)
        tx(*val.to_bytes(width, "little"))
        return le_hex(val, width)

    for _ in range(n):
        op = rng.choice(["LDS", "STS", "LD", "ST", "LDCS", "STCS", "REPEAT", "KEY"])
        if op in ("LDS", "STS"):
            aw, dw = rng.randint(1, 4), rng.randint(1, 4)
            tx((0x00 if op == "LDS" else 0x40) | (aw - 1) << 2 | (dw - 1))
            a = tx_val(aw)
            d = rx(dw) if op == "LDS" else tx_val(dw)
            want.append(f"{op} {a} {d}")
        elif op in ("LD", "ST"):
            ptr, dw = rng.randrange(4), rng.randint(1, 4)
            tx((0x20 if op == "LD" else 0x60) | ptr << 2 | (dw - 1))
            item = rx if op == "LD" else tx_val
            want.append(f"{op} {PTR_NICE[ptr]} {item(dw)}")
        elif op in ("LDCS", "STCS"):
            reg = rng.randrange(16)
            tx((0x80 if op == "LDCS" else 0xC0) | reg)
            d = rx(1) if op == "LDCS" else tx_val(1)
            want.append(f"{op} {CS_NAME.get(reg, f'r{reg}')} {d}")
        elif op == "KEY":
            tx(0xE0)
            want.append(f"KEY {tx_val(8)}")
        else:
            # REPEAT n: the next LD/ST moves n + 1 data items.
            rw, count = rng.randint(1, 4), rng.randint(0, 4)
            tx(0xA0 | (rw - 1))
            tx(*count.to_bytes(rw, "little"))
            want.append(f"REPEAT {le_hex(count, rw)}")
            nxt, ptr, dw = rng.choice(["LD", "ST"]), rng.randrange(4), rng.randint(1, 4)
            tx((0x20 if nxt == "LD" else 0x60) | ptr << 2 | (dw - 1))
            item = rx if nxt == "LD" else tx_val
            items = [item(dw) for _ in range(count + 1)]
            want.append(" ".join([nxt, PTR_NICE[ptr]] + items))
    return words, replies, want


async def scenario(b, rng):
    words, replies, want = make_session(rng, 14)
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "pdi_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, side_base=CLK, out_base=DATA, set_base=DATA,
                       set_count=1, out_right=True, crc_out=True, crc_poly=0x8000)
    b.gpio(PdiDevice(replies))
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, (1 << CLK) | (1 << DATA))   # CLK and DATA idle high
    await b.write(A_PIN_OE, 1 << DATA)                   # programmer drives DATA
    await b.start(1)
    await b.send(0, words)
    await b.run(8 * 50 * (DIV + 1))                      # last frames leave the FIFO
    return want
