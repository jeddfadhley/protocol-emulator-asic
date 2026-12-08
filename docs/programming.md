# Programming PEMU

## At a glance

- A protocol is a short program: assembly in a `.pasm` file, assembled to 16-bit words.
- A completing instruction takes `1 + delay` engine ticks plus any stalls.
- The host (a PC or the demo board's RP2040) loads the program over SPI and feeds data through FIFOs.
- Start from a working example in [`sw/programs/`](../sw/programs).

![Screen recording of the playground: a message is typed, Run is pressed, engine 1 receives the text and the waveform zooms in to single bits](media/clips/playground-uart.gif)

**Edit and run it now:** open the [serial example in the playground](playground/index.html#uart), change the program and press Run.

This guide shows how to write a protocol for PEMU. The normative details are
in [isa.md](isa.md). Working examples are in [`sw/programs/`](../sw/programs).
See [Recipes](recipes.md) for reusable routines with runnable examples.

## Engine timing and data flow

Each of the three engines has 512 instruction words in eight pages of
64. The nine-bit PC can advance between pages. A jump stays in the
current page unless `page` selects another, as in the assembler's
`ljmp` instruction pair. When reading the PC over SPI, use `PCn` for
all nine bits. In `STATUS`, PC bits 0–4 are at bits 0–4 and PC bit 5
is at bit 15.

A tick takes `CLKDIV + 1` system clocks in steady operation. The
unsigned 16-bit divider covers 1 to 65,536 clocks per tick. A
completing instruction uses one tick, any stall ticks, and its encoded
delay. A timed WAIT that traps skips its delay.

The TX FIFO supplies the output shift register (OSR). OUT shifts bits
to pins or registers. IN shifts source bits into the input shift
register (ISR), which PUSH can send to the RX FIFO.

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
carry a `side` value. Its n bits come before the `5 - n` delay bits in
the encoding. Bit 0 of the value maps to `SIDE_BASE`, and the pins wrap
at 16. With `.side_set n pindirs` it updates directions, where 1 means
drive. With `.side_set n` it updates output values. A side-set write
wins over an instruction write to the same pin and register. It happens
on each evaluation, even while a WAIT stalls or when SKIP cancels the
instruction. The engine does no side-set writes during the delay.

When engines share a pin or flag, writes apply in order from engine 0
through engine 2, then the host. Each writer overrides only the bits
it writes. An engine testing a flag sees the value from before the
current clock edge.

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
| `pull [ifempty] [block\|noblock]` | replace OSR and clear its count when the pull succeeds |
| `mov <dst>, [~\|::]<src>` | dst: `pins x y crc pindirs pc isr osr`; `~` inverts, `::` bit-reverses |
| `mov pins, <src> late` | like `mov pins`, but the pins change half a clock later (10 ns resolution at 50 MHz) |
| `set <dst>, <0-31>` | dst: `pins x y pindirs` |
| `set flag, <n>` / `clr flag, <n>` | raise or clear event flag n |
| `mov x, x + <src>` / `mov y, y + <src>` | add, modulo 2^16 |
| `skip <cond>` | cancel the next instruction's operation while keeping its side-set and encoded delay |
| `wake <cond>` | the next `wait` also ends when cond holds |
| `nop` | `mov y, y` |

Conditions for `skip` and `wake`: `x<y`, `x>=y`, `x==y`, `x!=y`,
`xneg` (X bit 15), `xodd` (X bit 0), `txdata` (TX FIFO not empty),
`rxfull`, `pin` (JMP_PIN high), `osre` (OSR count at or above
`PULL_THRESH`), `flag <n>`, and any of
them with `!` in front. See isa.md section 2.5.

### Shifts, scratch registers and computed jumps

- Pull when you want to replace the whole OSR, including unread bits.
  Use `pull ifempty` to keep the old OSR while its count is below
  `PULL_THRESH`. Counts saturate at 16, and a threshold field of zero
  means 16. With autopull off, `jmp !osre` still branches while the
  count is below the threshold. You can use it to control a loop that
  drains one word.
- `in pins, n` reads n consecutive pins from `IN_BASE`, wrapping at
  pin 15. The first pin supplies bit 0 of the group. `mov x, pins`
  reads the full rotated group. `out x, n` puts n bits in the low end
  of X and zero-fills the rest. `mov pins, x` and `mov pindirs, x` use
  the low `OUT_COUNT` bits and preserve the other pins.
- Double X modulo 65,536 with `mov x, x + x`. To save X while using it
  for another calculation, use `mov isr, x` and later `mov x, isr`.
  This replaces ISR and resets its count. OSR can also hold scratch
  data using `mov osr, x`, which resets the OSR count. `mov x, osr`
  and `in osr, n` read the OSR without consuming any of it.
- `jmp x--, loop` tests X before decrementing it. An initial value of
  N − 1 gives N passes through a loop that ends with this instruction.
  The fall-through test at zero leaves X at `0xFFFF`. The same rule
  applies to Y.

A computed jump can dispatch to a table of instructions in the same
page. This example starts at logical PC 0 and uses the low two bits
of a FIFO word (`OUT_RIGHT = 1`, autopull off). There is one jump
instruction per entry. The handlers go elsewhere in the same page.

```text
    jmp dispatch
table:
    jmp handle_0
    jmp handle_1
    jmp handle_2
    jmp handle_3
dispatch:
    pull block
    out x, 2
    set y, 1
    mov x, x + y
    mov pc, x
```

Keep the table base in the calculation in sync with the table's
logical word offset. `mov pc, x` and `out pc, n` use the low six bits
of their value and the current page, or the page selected by a
preceding `page`. The hardware adds `ORIGIN` to the low six PC bits
when fetching, so there is no carry into the page. Load all reachable
words before enabling the engine.

### CRC, parity and XOR

Enable `CRC_IN` for one-bit IN instructions or `CRC_OUT` for one-bit
OUT instructions. `in null, 1` feeds a zero and `out null, 1` feeds the
bit shifted from OSR without writing it to a destination. For running
parity, start at zero and set `CRCPOLY = 0x8000` in 16-bit mode. After
feeding the data one bit at a time, CRC bit 15 is the XOR of all fed
bits. For bytewise XOR, use `CRCPOLY = 0x0100` and feed complete bytes
MSB first. After each byte, CRC bits 15–8 hold the running XOR. See the
[CRC XOR recipe](recipes.md#2-xor-bytes-and-compute-parity-with-the-crc-unit).

For a wide CRC, enable `CRC32` and place the polynomial and preset at
the top of their 32-bit register pairs. For example, a 24-bit preset
of `0x123456` goes in `CRC = 0x1234` and `CRC_X = 0x5600`. Firmware can
write the low half to CRC, use `mov crc, crc swap`, then write the high
half. With `CRC_FCS` set, a firmware read of CRC returns the visible
half complemented and bit-reversed, with the first FCS bit at bit 0.
The host still reads the raw register. See the [CRC unit](isa.md#23-crc-unit)
for how to advance the wide CRC during FCS output.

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

- **Count ticks per bit first**, then choose `CLKDIV`. Make every path
  through the loop take the same number of ticks. Account for stalls
  on any path that waits for pins, FIFO space or data.
- **Wrap is free.** `.wrap` costs no cycles, so use it instead of a trailing
  `jmp`.
- **Branch on data** with `out x, 1` followed by `jmp !x, ...`.
- **Compare and branch on anything:** `skip <cond>` then `jmp`.
  A cancelled jump uses its own encoded delay. With zero delays,
  `skip x>=y` followed by `jmp short` takes two ticks either way.
- **Measure time:** `mov x, ~time` at the start, `mov x, x + time` at
  the end: X = elapsed ticks - 1. Add with `mov x, x + y`.
- **Wait for either of two things:** `wake txdata` then `wait 0 pin 1`
  ends on whichever happens first. Re-test afterwards (`jmp pin`) to see
  which it was.
- **Pin levels at reset.** `ui_in[7]` sets the initial level of dedicated
  outputs 8–14 at the last rising reset edge. In normal operation it
  is input pin 15. Writing output bit 15 changes only the internal
  latch. SPI CS_N, SCK and MOSI share the dedicated inputs for pins
  12–14. The dedicated outputs for those pins are separate, and
  `uo_out[7]` is reserved for SPI MISO.
- **Open drain.** On pins 0–7, hold the output latch low and use
  `pindirs` to drive or release the line. Fit an external pull-up for
  the released state. The bench models a pull-up, and on-chip loopback
  reads a released pin as 1. For pad input, allow two system clocks
  from the edge that samples a new level to the instruction that uses it.
- **Timeouts** make protocols robust: `wait 1 pin 1 timeout` with
  `.trap recover` handles a stuck bus without help from the host.
- **The engines** (three on v5) can cooperate through event flags (`set flag` and
  `wait 1 flag`), for example one engine receiving while the other answers.
- **Loopback mode** (`CTRL.LOOPBACK`) connects the engines to each other's
  outputs, so you can test a protocol pair entirely on-chip.
- **DMA bursts.** Stage transmit data in the 1,024-word packet RAM via
  `RAM_ADDR` and `RAM_DATA`. Start the engine's DMA channel using
  `DMAn_ADDR` and `DMAn_COUNT`. DMA moves words from RAM to TX FIFO
  or from RX FIFO to RAM. Channel 2 uses the wide channel 0 registers
  with `BANK.ENG` set.
- **Half-clock timing:** `mov pins, x late` places an edge between two clock
  edges. `eth_tx` uses it for 50 ns half bits from a 50 MHz clock.
- **Continuous capture.** Set wide DMA `COUNT` to `0x7FF` to use all
  1,024 words as a ring buffer. With the legacy DMA register, count 255
  selects continuous operation within the first 128 words.
- **Differential outputs:** set `PINCFG.DIFF` and every write the engine
  makes to `OUT_BASE` also goes, inverted, to `OUT_BASE + 1` (mod 16), with
  the same direction. Choose bases 0–13 for two output wires or 0–6 if
  both wires must also release. Another engine or the host can still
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
- **Relocating short programs.** `ORIGIN` is a multiple of four from
  0 to 60. It rotates the fetch addresses within each page. An engine
  can hold two short programs at distinct offsets in page 0 and switch
  between them by changing `PROG` and restarting.

## Example programs

| Program | What it shows |
|---------|---------------|
| `uart_tx.pasm`, `uart_rx.pasm` | basic timing, framing-error flag |
| `spi_master.pasm` | side-set clock, autopush/autopull, 4 instructions; MISO sampled on the falling edge (the input synchronizer's 2-clock delay), SCK held high while the RX FIFO is full |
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
- **CRC unit.** The left-justified CRC supports polynomials up to 32
  bits and takes data from one-bit IN or OUT instructions. The SD-card
  example uses CRC-7.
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
  instruction, but the cancelled instruction still takes its tick and drives
  its side-set, so both outcomes of a branch take the same time. PIO's
  conditional jumps are also single-cycle, but have far fewer conditions;
  PEMU's include X < Y, X == Y, FIFO levels and any event flag.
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
- **Engine width.** PEMU has three 16-bit engines. PRU is a 32-bit
  RISC core.
