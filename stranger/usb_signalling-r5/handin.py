"""USB low-speed signalling transmitter on Chronium: host side.

Engine 1 (bitclock.pasm) raises event flag 0 every 33, 33, 34 clocks (1.5 Mb/s).
Engine 0 (usb_ls_tx.pasm) makes the packet: SYNC, PID byte with its check
nibble, data bytes, CRC16, NRZI, bit stuffing, EOP and idle J, one bit cell per
flag. The host only copies the message's fields into packet RAM (word 0: the
4-bit PID code, words 1..n: the data bytes as given) and starts TX DMA channel 0,
which feeds engine 0's TX FIFO: n + 3 host writes per message.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))

A_CTRL, A_FLAGS, A_PC0 = 0x60, 0x61, 0x76

_tx = assemble_file(os.path.join(HERE, "usb_ls_tx.pasm"))
_clk = assemble_file(os.path.join(HERE, "bitclock.pasm"))
IDLE_PC = _tx.labels["idle"]          # engine 0 waits here (blocking pull) between packets

TX_CFG = EngineConfig(clkdiv=0, out_base=8, out_count=2, set_base=8, set_count=2,
                      out_right=True, autopull=True, pull_thresh=8,
                      crc_out=True, crc_poly=0x8005, crc_init=0xFFFF)
CLK_CFG = EngineConfig(clkdiv=0)


async def _pc(bench):
    return await bench.read(A_PC0, pop=False)


async def _wait_pc(bench, want_idle, polls=200_000):
    for _ in range(polls):
        if (await _pc(bench) == IDLE_PC) == want_idle:
            return
        await bench.run(8)
    raise TimeoutError("engine 0 did not reach the expected state")


async def setup(bench):
    await bench.write(A_CTRL, 0)                       # both engines stopped
    await bench.apply(load_writes(0, _tx) + config_writes(0, _tx, 0, TX_CFG))
    await bench.apply(load_writes(1, _clk) + config_writes(1, _clk, 0, CLK_CFG))
    await bench.write(A_FLAGS, 0)
    await bench.write(A_CTRL, 0x3 | 0x3 << 4)          # enable + restart engines 0 and 1
    await _wait_pc(bench, True)                         # J driven for 3 bit times, idle


async def send(bench, msg):
    pid = int(msg["pid"]) & 0xF
    data = [int(b) & 0xFF for b in msg.get("data", [])]
    await _wait_pc(bench, True)                         # previous packet fully on the wire
    await bench.ram_write(0, [pid] + data)              # 1 + (n + 1) writes
    await bench.dma(0, 0, len(data) + 1)                # 1 write: TX DMA, RAM 0.. -> FIFO
    await _wait_pc(bench, False)                        # engine 0 has taken this packet


async def finish(bench):
    await _wait_pc(bench, True)                         # EOP and 3 bit times of J done
