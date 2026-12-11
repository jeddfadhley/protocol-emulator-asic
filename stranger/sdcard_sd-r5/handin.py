"""SD card bus (SD mode) host, command line, on Chronium engine 0.

The firmware (sd_cmd_host.pasm) generates CLK, the 48-bit command token
(start, transmission bit, index, argument, CRC7 from the CRC unit, end bit),
releases CMD for the card's answer and keeps CLK running. The host only
pushes the message's fields: cmd index, arg[31:16], arg[15:0].
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
A_CTRL = 0x60
A_FLAGS = 0x61
ENGINE = 0


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "sd_cmd_host.pasm"))
    cfg = EngineConfig(clkdiv=67, out_base=0, out_count=1, set_base=0, set_count=1,
                       side_base=8, autopull=True, pull_thresh=16,
                       crc_out=True, crc_poly=0x1200, crc_init=0)
    for a, v in load_writes(ENGINE, prog, 0) + config_writes(ENGINE, prog, 0, cfg):
        await bench.write(a, v)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    c, a = int(msg["cmd"]), int(msg["arg"])
    await bench.send(ENGINE, [c & 0x3F, (a >> 16) & 0xFFFF, a & 0xFFFF])


async def finish(bench):
    # done when the TX FIFO is empty and the firmware has raised flag 0
    # (set after the response window and trailing cycles of the last command)
    while True:
        st = await bench.status(ENGINE)
        if ((st >> 5) & 7) == 0 and (await bench.flags()) & 1:
            return
        await bench.run(200)
