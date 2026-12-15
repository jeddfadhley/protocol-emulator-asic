"""Task f03b: receive TESSERA on Chronium (engine 0, tessera_rx.pasm).

The firmware finds the edges, times every run, classifies it (through a
class table in packet RAM, read with the MAC's RD command), assembles the
channel and the 12-bit values, checks the symbol count and the check digits,
and writes tagged words to packet RAM from word 800 on (MAC WR):
    0x0010 | C   channel        0x2000 | V   one value
    0xFFFE       frame complete (count and check verified)
    0xFFFF       error: the capture is invalid, the engine has stopped
The host only waits for the signal to end, reads those words and puts them
into {"ch": C, "vals": [...]} objects.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.host import ext_writes
from pemu.model import A_CTRL, A_MAC_CTRL, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
PASM = os.path.join(HERE, "tessera_rx.pasm")

LINE_PIN = 8            # wire 0 = ui_in[0] = chip pin 8
OUT_BASE = 800          # first output word in packet RAM
TABLE_WORDS = 800       # class table, index = the measured X (tessera_rx.pasm)
TIMEOUT = 586           # the high-run wait traps when the run reaches 600 (calibrated)
# line decoder as a delay line for START falls (see tessera_rx.pasm)
LINECFG = LINE_PIN | 1 << 13            # NRZ, RX_PIN 8, SYNC_FALL; EN is bit 4
BITINC, SAMPLE = 64, 32                 # a bit 128 clocks after each fall
START_DELAY = 128                       # fall-to-timestamp delay of the idle path (calibrated)

INV = 55                # codes: see tessera_rx.pasm
P_OK, SL_OK, SH_OK = 52, 53, 54
WINDOWS = [(33, 47), (72, 88), (111, 129), (150, 170)]


def _rev16(v):
    return int(f"{v & 0xFFFF:016b}"[::-1], 2)


def class_table():
    t = []
    for i in range(TABLE_WORDS):
        n = i + 1                       # run length, where X = length - 1
        low = INV
        for d, (a, b) in enumerate(WINDOWS):
            if a <= i <= b:             # symbol low: X = L
                low = 48 + d
        if 186 <= n <= 214:
            low = P_OK
        high = INV
        if 372 <= n + START_DELAY <= 428:   # index = START low - D - 1
            high = SL_OK
        if 88 <= n <= 112:
            high = SH_OK
        t.append(low | _rev16(high))
    return t


def _program():
    prog = assemble_file(PASM)
    lab = prog.labels
    # the dispatch stubs must sit at words 48..55 of pages 0 and 1
    assert lab["sym_high"] == 34 and lab["error0"] == 43 and lab["p_ok"] == 64 and lab["trap"] == 128, lab
    assert lab["sl_ok"] < 112 and lab["halt1"] < 112 and lab["halt0"] < 48
    return prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=0, in_base=LINE_PIN, jmp_pin=LINE_PIN, pull_thresh=12,
                       timeout=TIMEOUT, x=OUT_BASE)
    await bench.apply(load_writes(0, prog, 0) + config_writes(0, prog, 0, cfg))
    await bench.apply(ext_writes(0, {1: BITINC, 2: SAMPLE, 0: LINECFG}))
    await bench.apply(ext_writes(0, {0: LINECFG | 1 << 4}))
    await bench.write(A_MAC_CTRL, 4 | 0)          # MAC enabled, owned by engine 0
    await bench.write(A_RAM_ADDR, 0)
    for w in class_table() + [0] * (1024 - TABLE_WORDS):
        await bench.write(A_RAM_DATA, w)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def receive(bench, info):
    k = info["messages"]
    # the firmware finishes a frame about 650 clocks after its last rising
    # edge, which is inside the signal's final idle; wait for the end
    await bench.run(info["clocks"] + 4000)
    msgs = []
    if k == 0:
        return msgs
    await bench.write(A_RAM_ADDR, OUT_BASE)
    cur = None
    for _ in range(11 * k + 1):                   # at most 2 + 9 words per message, + 1
        w = await bench.read(A_RAM_DATA)
        if w == 0xFFFF or w == 0:                 # error, or nothing more written
            break
        if w == 0xFFFE:
            if cur is not None:
                msgs.append(cur)
            cur = None
            if len(msgs) == k:
                break
        elif w & 0xFFF0 == 0x0010:
            cur = {"ch": w & 15, "vals": []}
        elif w & 0xF000 == 0x2000 and cur is not None:
            cur["vals"].append(w & 0xFFF)
    return msgs
