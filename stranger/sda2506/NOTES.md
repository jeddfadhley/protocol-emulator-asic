# sda2506 on PEMU

**Claimed grade: pass**

Judge's last output line:

    sda2506: PASS  (39257 clocks, decoder sda2506)

I also ran the stand-in decoder on seeds 0-39: all 40 passed. The second
judge (real `sigrok-cli`) could not run here because `sigrok-cli` is not
installed (`python3 -m pemu.sigrok_cli compare` failed with FileNotFoundError).
`--export` itself worked.

## Firmware

`sda2506_ctrl.pasm`: **9 instructions**, one engine (engine 0), `.side_set 2`.

- Side-set bit 0 = CLK (pin 8, uo_out[0]), bit 1 = CE (pin 9, uo_out[1]),
  OUT pin = DATA (pin 10, uo_out[2]). Shift right (LSB first). CLKDIV 9.
- One bit = 8 ticks (4 with CLK low, 4 with CLK high). DATA changes while
  CLK is low and is steady at the CLK rising edge.
- Each command: 16 bits with CE high, then DATA set to the mode level,
  CE falls (the command executes), CE rises again (CE idles high).

## What the host does

- Setup only: it loads and configures the engine and sets CE's idle level
  high with `PIN_SET`, as the UART example does for TX.
- Feeding data: it packs each random command into two FIFO words. Word 1
  holds the 16 bits in wire order: data[7:0], then addr[6:0], then CB.
  Word 2 holds the DATA level for the CE falling edge. The host computes
  nothing the protocol needs (no checksum), so the grade is a plain pass.

## Messages

The scenario sends 24 random commands from `rng`: writes (7-bit address,
8-bit data), erases (address) and reads (address). The annotation class is
`cmd`: `Write to AA: DD`, `Erase: AA`, `read`.

## How I read the decoder (decisions)

- The decoder takes a command bit on a CLK **rising** edge while CE = 1, and
  it acts on a CE **falling** edge. The newest bit is CB. The 7 bits before
  it are the address, taken LSB first on the wire. The 8 bits before those
  are the data, also LSB first. If CB = 0 it is a read. If CB = 1, DATA at
  the CE falling edge chooses write (0) or erase (1). Write and erase are
  only shown at the next CE rising edge, so CE must return high after every
  command, which makes high its idle level. That is why the channel is
  named CE# and yet idles high here: I followed the decoder's logic, not
  the name.
- I always clock 16 bits, including for reads and erases. The decoder only
  looks at the last 8 bits for those, and they come out correct.
- **Reads have no data phase.** The device would answer a read by driving
  DATA while the controller clocks CLK with CE low. I left that out: the
  `cmd` class shows only `read`, and it would need a bidirectional DATA pin
  plus a device model. The firmware never moves CLK while CE is low, so the
  decoder's data-mode branch (and its `skip` of
  `int(2.5 * 1e6 / samplerate)` = 0 samples) is never used. The `databyte`
  annotations in the trace are the decoder's own `addr:`, `CB:`, `data:`
  and `read:` fields for each command.
- CLK, DATA and CE never change on the same sample at a CE edge, so the
  decoder's edge matching is never ambiguous.

## Manual: hard, missing or unclear

- programming.md "Syntax" and isa.md §3 say the top `SIDE_COUNT` bits are
  the side value, but neither says which side-set bit goes to which pin.
  I assumed bit k drives pin `SIDE_BASE + k`, as for OUT/SET ("Pin writes",
  §3). The passing trace confirms it.
- programming.md "Assembler": `python3 -m pemu.asm` only works from `sw/`
  or with `PYTHONPATH=sw`, as it says; from the repository root it fails.
  That is minor.
- Nothing else was missing for this protocol. It needs only side-set, OUT
  and the FIFO.
