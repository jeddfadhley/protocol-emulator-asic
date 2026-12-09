"""Five-minute check: assemble uart_tx, run it on the cycle-exact model, decode "Hi" from uo_out[4].

Run from sw/:  python3 hello_uart.py
"""
from pemu import Core, assemble_file, EngineConfig, load_writes, config_writes, ctrl
prog = assemble_file("programs/uart_tx.pasm")
cfg = EngineConfig(clkdiv=53, out_base=12, set_base=12, set_count=1, out_right=True, x=7)
chip = Core(); chip.reset()
w = load_writes(0, prog) + config_writes(0, prog, 0, cfg) + [(0x66, 1 << 12), (0x60, ctrl(enable=1, restart=1))]
w += [(0x4F, ord(c)) for c in "Hi"]                   # engine 0's TX FIFO
for a, v in w:
    chip.clock(we=True, addr=a, wdata=v)
tx = []
for _ in range(432 * 25):                             # 432 clocks per bit: 115,741 baud at 50 MHz
    chip.clock()
    tx.append(chip.outputs()[2] >> 4 & 1)             # uo_out[4]
out, i = "", 0
while i < len(tx) - 4320:                             # decode 8N1
    if tx[i] == 0:
        out += chr(sum(tx[i + 648 + 432 * k] << k for k in range(8))); i += 4104
    else:
        i += 1
print(out)                                            # Hi
