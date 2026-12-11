"""AVR PDI programmer on Chronium (Round 5 hand-in).

Engine 1 (pdi_clk.pasm) runs PDI_CLK (pin 8) at 1 MHz forever and marks each
falling edge with flag 0. Engine 0 (pdi_data.pasm) does everything on
PDI_DATA (uio 0): enabling idle, building the instruction byte from the
fields, framing (start, LSB first, even parity, 2 stops), counting operand
and reply bytes, releasing the line and clocking through guard time and
reply. The host only passes the message's fields: one header word with the
opcode and the small fields as given, then one word per operand byte.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_FLAGS, A_MAC_CTRL, A_PC0, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, CLK = 0, 1
OPS = {"LDS": 0, "LD": 1, "STS": 2, "ST": 3, "LDCS": 4, "REPEAT": 5, "STCS": 6, "KEY": 7}
_idle_pcs = ()


async def setup(bench):
    global _idle_pcs
    data = assemble_file(os.path.join(HERE, "pdi_data.pasm"))
    clk = assemble_file(os.path.join(HERE, "pdi_clk.pasm"))
    dcfg = EngineConfig(clkdiv=0, out_base=0, out_count=1, set_base=0, set_count=1,
                        in_base=0, jmp_pin=0, out_right=True, pull_thresh=8,
                        crc_out=True, crc_poly=0x8000)
    ccfg = EngineConfig(clkdiv=0, side_base=8)
    await bench.write(A_CTRL, 0)
    await bench.apply(load_writes(DATA, data, 0) + config_writes(DATA, data, 0, dcfg))
    await bench.apply(load_writes(CLK, clk, 0) + config_writes(CLK, clk, 0, ccfg))
    await bench.write(A_PIN_OUT, 0x0101)        # PDI_DATA high, PDI_CLK high
    await bench.write(A_PIN_OE, 0x0001)         # drive PDI_DATA
    await bench.write(A_FLAGS, 0)
    await bench.write(A_MAC_CTRL, 4 | DATA)     # MAC on, owned by the data engine
    await bench.write(A_CTRL, ctrl(enable=3, restart=3))
    _idle_pcs = (data.labels["idle"], data.labels["idlechk"],
                 data.labels["idlechk"] + 1, data.labels["idlechk"] + 2)


def _le(v, n):
    return [(v >> (8 * i)) & 0xFF for i in range(n)]


def words_for(msg):
    op = msg["op"]
    code = OPS[op]
    if op in ("LDS", "STS"):
        a, d = msg["asize"], msg["dsize"]
        hdr = code | a << 3 | d << 6
        body = _le(msg["addr"], a) + (_le(msg["value"], d) if op == "STS" else [])
    elif op in ("LD", "ST"):
        d = msg["dsize"]
        n = msg.get("items", 1) if op == "LD" else len(msg["values"])
        hdr = code | msg["ptr"] << 3 | d << 5 | n << 8
        body = [b for v in msg.get("values", []) for b in _le(v, d)] if op == "ST" else []
    elif op in ("LDCS", "STCS"):
        hdr = code | msg["reg"] << 3
        body = [msg["value"] & 0xFF] if op == "STCS" else []
    elif op == "REPEAT":
        d = msg["dsize"]
        hdr = code | d << 3
        body = _le(msg["count"], d)
    elif op == "KEY":
        hdr = code
        body = _le(msg["key"], 8)
    else:
        raise ValueError(op)
    return [hdr] + body


async def send(bench, msg):
    await bench.send(DATA, words_for(msg))      # polls TX FIFO space (reads only)


async def finish(bench):
    # Wait (reads only) until the FIFO is empty and the data engine is back in
    # its idle loop: the last frame, and any reply, has been clocked.
    stable = 0
    while stable < 3:
        st = await bench.status(DATA)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and pc in _idle_pcs:
            stable += 1
        else:
            stable = 0
        await bench.run(20)
