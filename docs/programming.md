# Programming PEMU

## At a glance

- A protocol is a short program: assembly in a `.pasm` file, assembled to 16-bit words.
- Timing is counted in ticks: section 2.1 of the ISA gives the fixed redirect cost for each encoding and target.
- The host (a PC or the demo board's RP2040) loads the program over SPI and feeds data through FIFOs.
- Start from a working example in [`sw/programs/`](../sw/programs).

![Screen recording of the playground: a message is typed, Run is pressed, engine 1 receives the text and the waveform zooms in to single bits](media/clips/playground-uart.gif)

**Edit and run it now:** open the [serial example in the playground](playground/index.html#uart), change the program and press Run.

This guide shows how to write a protocol for PEMU. The normative details are
in [isa.md](isa.md). Working examples are in [`sw/programs/`](../sw/programs).

## The model in one paragraph

An engine runs a program in a loop. Each of the three engines has its own
512-word instruction memory: 8 pages of 64 words. A program up to 64
instructions fits in one page; a longer one runs on into the next page, and a jump to another page
is `page n` then `jmp` (the assembler's `ljmp`). While the engine runs, an ordinary
instruction takes `1 + delay` **ticks**, each `CLKDIV + 1` clocks. At `CLKDIV = 0`,
a zero-delay jump that requires a refill reserves a second tick, including when
its condition is false or SKIP cancels it. [ISA timing table](isa.md#21-ticks-and-timing)

Data arrives from the host through the TX FIFO into the output shift register (OSR), and `OUT` moves bits
from the OSR to pins or registers. `IN` moves bits from pins into the input
shift register (ISR), which goes back to the host through the RX FIFO.
**Side-set** changes up to 3 pins (such as a clock line) in the same tick as
any other instruction.

## Assembler

```
python3 -m pemu.asm programs/uart_tx.pasm             # hex words to stdout
python3 -m pemu.asm prog.pasm -o prog.hex
```

Run it from `sw/`, or put `sw/` on `PYTHONPATH`. From Python,
`pemu.assemble(text)` returns a `Program` with `.code`, `.wrap_bottom`,
`.wrap_top`, `.side_count` and `.trap`.

### Syntax

```
.program name           ; optional
.pipelined              ; optional timing annotation, emits zero words
.side_set 1             ; 0-3 side-set bits; add "pindirs" to drive directions
.define BAUD_TICKS 8    ; named constant
.trap handler           ; label to jump to when a WAIT ... timeout expires
.wrap_target            ; loop start (default: first instruction)
.wrap                   ; loop end (default: last instruction)
label:
    instr operands  [side v]  [delay]
.word 0x1234            ; raw instruction word
```

Comments start with `;` or `//`. With `.side_set n`, every instruction must
carry a `side` value, and the delay field shrinks to `5 - n` bits.

### Edge-timing report

Use `--edge-timing` to print timing instead of hex. The optional `--config`
file uses the same field names and defaults as Python's `EngineConfig`.
The assembler takes side-set width, direction mode and delays from the program.
Add `-o` to write hex while printing the report.

Each instruction lists the pins it may change and the clock offsets from its
evaluation. A value or output-enable write can take effect at offset 0.
A `late` value write can take effect at offset 0.5, on the falling edge.
The report includes side-set and differential mirroring. A write may leave
a pin unchanged. The proof covers runs with matched control decisions and
host access patterns. [Pad timing proof](verification.md#at-the-pads-on-the-whole-chip-formalni_padsh)

The first evaluation is clock 0. The report gives first offsets while the
schedule is fixed, and loop offsets from each listed loop entry. An edge
WAIT first samples the pin, then needs at least one more evaluation to
detect a change. An armed WAKE can complete that first evaluation, and
TIMEOUT zero can trap on it. Extra WAIT, FIFO or MAC retries add ticks.
Side-set applies on the initial sample and on each retry. Conditional
jumps, skips that affect control and computed jumps can select different paths.
A path period is the time to complete the listed traversal. Extra passes
through nested loops can extend it. The report covers
one engine with fixed configuration and assumes no host pin writes, restarts,
single steps or instruction-memory writes while it runs.

For the UART example below, save the following configuration as `uart.json`
and run the command from `sw/`.

```json
{"clkdiv":3,"out_base":8,"set_base":8,"set_count":1,"out_right":true,"x":7}
```

```sh
python3 -m pemu.asm programs/uart_tx.pasm --edge-timing --config uart.json --check uart-spec.json
```

Save this as `uart-spec.json`.

```json
{"constraints":[{"name":"UART bit period","loop":"bitloop","kind":"period","min":32,"max":32}]}
```

The report marks the initial `pull` as runtime-dependent. Each time
`bitloop` repeats, the `out` can change pin 8 at loop offset 0. The `out`
and jump take 1 and 7 ticks respectively. At four clocks per tick the
32-clock period passes. Consecutive equal bits can leave pin 8 unchanged.

A constraint selects a loop by entry label, numeric address as a string, or
the printed `entry..end` name. Bounds are inclusive and in chip clocks.
Use `"kind":"high"`, `"low"` or `"pulse"` with a `pin` to check high,
low or both pulse widths across repetitions of the selected traversals,
including a change of branch on consecutive visits to their entry. A
constant-level traversal can extend a pulse indefinitely. Pulse checks
use constant writes to the pad value by default. Use `"signal":"enable"` to
check GPIO drive and release durations. A constraint fails if the report cannot
establish its timing. Set `"no_stall":true` to check the minimum timing
of each selected traversal, including any initial edge sample and excluding
additional runtime retries. The command
exits with status 1 if any constraint fails.

### Instructions

| Syntax | Effect |
|--------|--------|
| `jmp [cond,] target` | cond: `!x`, `x--`, `!y`, `y--`, `x!=y`, `pin`, `!osre` |
| `wait <0\|1> gpio <n> [timeout]` | wait for absolute pin n to reach the level |
| `wait <0\|1> pin <n> [timeout]` | wait for pin IN_BASE + n |
| `wait <0\|1> edge <n> [timeout]` | wait for a transition to the level on IN_BASE + n (n = 0-7) |
| `wait any edge <n> [timeout]` | wait for any change of IN_BASE + n from the level first seen |
| `wait <0\|1> flag <n> [timeout]` | wait for event flag n (waiting for 1 also clears it) |
| `in <src>, <1-16>` | src: `pins x y null crc time isr osr` |
| `out <dst>, <1-16>` | dst: `pins x y null pindirs pc isr` |
| `push [iffull] [block\|noblock]` | ISR to the RX FIFO |
| `pull [ifempty] [block\|noblock]` | TX FIFO to the OSR |
| `mov <dst>, [~\|::]<src>` | dst: `pins x y crc pindirs pc isr osr`; `~` inverts, `::` bit-reverses |
| `mov pins, <src> late` | like `mov pins`, but the pins change half a clock later (10 ns resolution at 50 MHz) |
| `set <dst>, <0-31>` | dst: `pins x y pindirs` |
| `set flag, <n>` / `clr flag, <n>` | raise or clear event flag n |
| `mov x, x + <src>` / `mov y, y + <src>` | add, modulo 2^16 |
| `skip <cond>` | cancel the next instruction if cond holds; it still takes its ticks |
| `wake <cond>` | the next `wait` also ends when cond holds |
| `nop` | `mov y, y` |

Conditions for `skip` and `wake`: `x<y`, `x>=y`, `x==y`, `x!=y`,
`xneg` (X bit 15), `xodd` (X bit 0), `txdata` (TX FIFO not empty),
`rxfull`, `pin` (JMP_PIN high), `osre` (OSR empty), `flag <n>`, and any of
them with `!` in front. See isa.md section 2.5.

## Worked example: UART transmitter

```
.wrap_target
    pull                    ; wait for a byte (line idles high)
    set pins, 0      [7]    ; start bit: 1 + 7 = 8 ticks
bitloop:
    out pins, 1             ; 1 tick
    jmp x--, bitloop [6]    ; 7 ticks -> 8 per data bit
    set pins, 1      [5]    ; stop bit: 6 ticks here ...
    set x, 7                ; ... + 1 here + 1 for the next pull = 8
.wrap
```

One bit is 8 ticks, so `CLKDIV = clk / (8 * baud) - 1`. The host configures
`out_base = set_base = TX pin`, `set_count = 1`, LSB-first (`out_right`), and
`X = 7`.

## Host side

The host writes registers over SPI (see the register map in
[isa.md](isa.md)). From Python, `pemu.host` builds the register writes:

```python
from pemu import assemble_file, EngineConfig, load_writes, config_writes, ctrl

prog = assemble_file("sw/programs/uart_tx.pasm")
cfg = EngineConfig(clkdiv=53, out_base=12, set_base=12, set_count=1, out_right=True, x=7)
writes = load_writes(0, prog) + config_writes(0, prog, 0, cfg)
writes += [(0x66, 1 << 12),                       # PIN_SET: TX idles high
           (0x60, ctrl(enable=1, restart=1))]     # start engine 0
```

On the Tiny Tapeout demo board, `sw/board/pemu_board.py` does this over
bit-banged SPI from MicroPython.

### SPI timing requirements

| Signal interval | Minimum (core clocks) |
|-----------------|----------------------:|
| SCK high | 4 |
| SCK low | 4 |
| `CS_N` high between frames | 1 |

Use SPI mode 0, MSB first, at up to `clk / 8`. Check both SCK pulse widths
when using an uneven duty cycle. Hold `CS_N` low through the final SCK falling
edge of each frame. See the [SPI timing requirements in the ISA](isa.md#spi-timing-requirements)
for how the core samples these signals.

## Tips

- **Count ticks per bit first**, then choose `CLKDIV`. For a fixed bit period,
  give each path through the loop the same duration, including any jump refill.
  Use the assembler's edge-timing report to check the resulting pin schedule.
- **Wrap is free.** `.wrap` costs no cycles, so use it instead of a trailing
  `jmp`.
- **Branch on data** with `out x, 1` followed by `jmp !x, ...`.
- **Compare and branch** with `skip <cond>` then `jmp`.
  At CLKDIV 0 with zero delays, `skip x>=y` followed by `jmp short`
  takes two clocks if `short` is resident, or three if it needs refilling.
  The classification takes the same time on both outcomes.
- **Measure time:** `mov x, ~time` at the start, `mov x, x + time` at
  the end: X = elapsed ticks - 1. Add with `mov x, x + y`.
- **Wait for either of two things:** `wake txdata` then `wait 0 pin 1`
  ends on whichever happens first. Re-test afterwards (`jmp pin`) to see
  which it was.
- **Safe power-up levels:** tie `ui_in[7]` high and the dedicated
  outputs start high instead of low.
- **Open-drain** (I2C, 1-Wire): keep `PIN_OUT` at 0 and drive `pindirs`.
  Side-set can drive directions too (`.side_set 1 pindirs`).
- **Timeouts** make protocols robust: `wait 1 pin 1 timeout` with
  `.trap recover` handles a stuck bus without help from the host.
- **The engines** (three on v5) can cooperate through event flags (`set flag` and
  `wait 1 flag`), for example one engine receiving while the other answers.
- **Loopback mode** (`CTRL.LOOPBACK`) connects the engines to each other's
  outputs, so you can test a protocol pair entirely on-chip.
- **Bursts at wire speed:** put the data in the packet RAM (`RAM_ADDR`,
  `RAM_DATA`) and start the engine's DMA channel (`DMA0`/`DMA1`). The DMA
  keeps the TX FIFO full, or empties the RX FIFO into the RAM, with no host
  traffic. `eth_tx` and `eth_rx` work this way.
- **Half-clock timing:** `mov pins, x late` places an edge between two clock
  edges. `eth_tx` uses it for 50 ns half bits from a 50 MHz clock.
- **Continuous capture:** a DMA `COUNT` of 255 never runs out: the channel
  writes the packet RAM as a ring buffer and the host follows `ADDR`
  (`usb_ls_rx` sniffing works this way).
- **Differential outputs:** set `PINCFG.DIFF` and every write the engine
  makes to `OUT_BASE` also goes, inverted, to `OUT_BASE + 1` (mod 16), with
  the same direction. Choose bases 0–13 for two output wires or 0–6 if
  both wires must also release. The other engine or the host can still
  write the mirror pin.
- **Re-lock on every edge:** a receiver that runs `wait any edge` before
  each sample never drifts, however far apart the two clocks are. Restart
  the wait a fixed number of clocks after each edge to skip transitions you
  don't want (see `eth_rx.pasm`).
- **Each engine has its own 512-word memory.**
  `load_writes(engine, prog)` selects it through `IMEM_SEL` (engine 0, 1 or
  2); `load_writes("both", prog)` loads the same program into engines 0 and 1
  in one pass (two UARTs, say), and a list such as `[0, 1, 2]` loads it into
  each. A program longer than 64 words goes at origin 0, written page by
  page through `IMEM_PAGE`. Memories start undefined at power-up on v5:
  write before use.
- **Programs are relocatable.** Jump targets are relative to `ORIGIN` (a
  multiple of 4, an offset within the 64-word page), so the same machine code works at any address, and an
  engine can hold two short programs and switch between them by rewriting
  `PROG`.

## Example programs

| Program | What it shows |
|---------|---------------|
| `uart_tx.pasm`, `uart_rx.pasm` | basic timing, framing-error flag |
| `spi_master.pasm` | side-set clock, autopush/autopull, 4 instructions; MISO sampled on the falling edge (the input synchronizer's 2-clock delay), `.trap high` caches the retry address so SCK stays high while the RX FIFO is full |
| `i2c_master.pasm` | open drain, clock stretching, repeated START, bus-timeout trap |
| `ws2812.pasm` | sub-microsecond pulse timing |
| `sd_cmd.pasm` | CRC unit generating SD-card CRC7 on the fly |
| `edge_stamp.pasm` | edge waits plus TIME capture (logic analyser) |
| `usb_ls_tx.pasm` | USB low-speed packets at 1.515 Mbit/s (33 clocks per bit at 50 MHz, +1.0%; USB allows ±1.5%) |
| `eth_tx.pasm`, `eth_rx.pasm` | 10BASE-T Ethernet: Manchester, link pulses, SFD hunt, DMA ([ethernet.md](ethernet.md)) |
| `usb_ls_rx.pasm` | USB low-speed receiver/sniffer: re-sync on every edge, timeout-driven sampling, ring DMA |
| `onewire.pasm` | 1-Wire master: open drain, one slot loop for reads and writes |
| `nec_ir.pasm` | NEC infrared remote decoder: timing by sampling, timeout trap drops cut-off frames |
| `ps2_host.pasm` | PS/2 host, both directions: device-driven clock; v4 waits for "clock or host data" with `wake` |
| `swd.pasm` | ARM Serial Wire Debug as a general half-duplex shifter ([`swdhost.py`](../sw/pemu/swdhost.py)) |
| `can_tx.pasm` | CAN transmitter: arbitration by read-back, timeout as bus-idle detector |
| `can_rx.pasm` | v4: CAN receiver that checks the CRC and acknowledges frames: add, skip, the OSR count as a counter, constant-time paths |
| `spi_device.pasm` | v4: the chip as an SPI peripheral (an emulated sensor); `wake pin` drops a transfer the controller cuts short |
| `quadrature.pasm` | v4: rotary encoder decoder; four states, each waits on one input with `wake` on the other; X is the position |
| `dht22.pasm` | v4: DHT22 temperature/humidity sensor; pulses timed with `mov x, ~time` / `mov x, x + time`, classified with `skip` |
| `dmx_rx.pasm` | DMX512 lighting fixture: break detection by timeout, keeps M channels from address N |

The last five were written after the hardware was frozen, as a test of how
flexible it is: see [new-protocols.md](new-protocols.md).

## Appendix: PEMU compared with RP2040 PIO and TI PRU


PIO inspired the shift-register and side-set model. PEMU adds features aimed
at robust protocols and at being verifiable:

- **Wait timeouts with a trap vector.** `wait 1 pin 1 timeout` jumps to a
  handler if the condition never comes, so a hung I2C bus, a missing 1-Wire
  device or an idle line is handled in firmware without host polling. PIO
  waits forever.
- **CRC unit.** A left-justified Galois LFSR with any polynomial up to 16
  bits (CRC-5/7/15/16) is fed by `IN`/`OUT` bit by bit. The SD-card example
  appends CRC7 in real time.
- **Edge waits and a timestamp counter.** `wait 1 edge n` and `in time, 16`
  make a logic analyser or pulse measurer in four instructions.
- **Wire-speed packet engine.** A packet RAM with per-engine DMA feeds the
  engines one word per clock if needed, so a 10 Mbit/s frame never waits for
  the slow host link. PIO's FIFOs need a CPU or DMA outside the block.
- **Half-clock output timing.** `mov pins, x late` moves an edge to the
  falling clock edge. That is how a 50 MHz chip sends 10BASE-T bits with
  two exact 50 ns halves.
- **Differential pairs and any-edge waits.** `PINCFG.DIFF` drives a pair from
  one bit (10BASE-T, RS-485), and `wait any edge` re-locks a receiver's
  timing on every transition, which is how `eth_rx` decodes Manchester at
  only 5 samples per bit.
- **Constant-time conditionals.** `skip <cond>` cancels the next
  operation while preserving its side-set, delay and redirect slot. PEMU
  conditions include X < Y, X == Y, FIFO levels and any event flag.
- **Wait for either of two events.** `wake txdata` + `wait 0 pin 1`
  ends on whichever comes first: a device starting to talk or the host
  having something to send.
- **Safe power-up.** `ui_in[7]` held high during reset (and for two
  clocks after) starts the dedicated outputs high, the idle level of UART
  and CAN.
- **On-chip loopback.** One engine can drive a protocol while the other
  receives it, with no external wiring. The demo-board self-tests (UART and
  Ethernet) use this.
- **Debuggable.** Single-step, readable PC/X/Y/ISR/OSR/status, sticky
  overflow and timeout flags.
- **Lossless host reads.** A FIFO word is only consumed once all 16 bits
  have reached the host. The verification flow found the bug that made this
  necessary.
- **Small.** Two 16-bit engines plus the packet RAM fit in the 8x4-tile
  slot. PRU is a full 32-bit RISC core.
