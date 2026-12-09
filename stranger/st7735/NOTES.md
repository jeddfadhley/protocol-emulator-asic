# st7735 on PEMU

**Claimed grade: pass**

Judge's last output line: `st7735: PASS  (19104 clocks, decoder st7735)`

The second judge (real sigrok-cli) could not be run here because `sigrok-cli`
is not installed in this sandbox. `--export` works, and
`pemu.sigrok_cli compare` fails only with `FileNotFoundError: 'sigrok-cli'`.

## Firmware

`st7735_tx.pasm` has **12 instructions** and runs on engine 0 only.

| Signal | Pin | Driven by |
|--------|-----|-----------|
| CLK    | 8 (uo_out[0]) | side-set bit 0 |
| CS#    | 9 (uo_out[1]) | side-set bit 1 |
| MOSI   | 10 (uo_out[2]) | `out pins, 1` (OUT_BASE) |
| DC     | 11 (uo_out[3]) | `set pins` (SET_BASE, SET_COUNT 1), chosen by `skip !xodd` |

The bus is SPI mode 0, MSB first. CLKDIV = 1 gives 4 ticks per bit
(8 clocks, 6.25 MHz). MOSI changes on the falling edge and the decoder
samples it on the rising edge. DC is set before the first bit of each byte
and held until after the 8th falling edge, which is where the decoder reads
it. CS# goes low when a byte starts and goes high only after a byte whose
"more" flag is 0. A FIFO underrun inside a transaction just holds CLK low
with CS# low, which is harmless.

## What the host does

The host configures the engine, sets CS# high with PIN_SET before
starting, and pushes one FIFO word per byte:
bit 15 = DC, bits 14..7 = the byte, bit 6 = "another byte follows under
the same CS#". That framing is data packing; the host computes nothing the
protocol needs.

## Messages and the checked class

There are 10 transactions from rng. Each holds 1–3 commands (any byte
0x00–0xFF), and each command has 0–12 random data bytes. After those
comes a final NOP command.

The judge compares a single annotation class. I chose `description` because
its text depends on the command byte, on DC (command versus data), and, for
unknown commands (most random bytes), on every data byte. The decoder writes a
command's description only when the *next* command byte arrives, so I send
a trailing NOP (0x00) to flush the last one. The NOP's own description is
never written, so it is not in the expected list. The expected texts copy the
decoder's META table. Data lengths stay under 127 to avoid the decoder's
"..." truncation at MAX_DATA_LEN.

As an extra check outside the judge, a script compared all three classes
(`command`, `data`, `description`) over 40 seeds, and every one matched.

## What was hard or unclear in the manual

- isa.md §3, "Pin writes", and the `PINCFG` row of the register table never
  say which side-set bit goes to which pin. I read the model
  (`fx.write_pins(..., side_base, sc, value)`) and found that bit k goes to
  SIDE_BASE + k, the same rule as other n-bit writes.
- isa.md §2 still says `PC` is 6 bits, which is out of date for v5's 9-bit
  PC. It made no difference here.
- The judge checks one annotation class, but this decoder puts commands and
  data in separate classes. I chose `description`, as explained above.
  For a known command (META) that text leaves out the data bytes, so the
  judge alone does not check data for those commands. The self-check
  above covers them.
