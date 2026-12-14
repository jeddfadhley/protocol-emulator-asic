# Programming Chronium

## At a glance

- A protocol is a short program: assembly in a `.pasm` file, assembled to 16-bit words.
- Timing is counted in ticks: each instruction takes `1 + delay` ticks plus any stalls, so you read the timing off the source.
- The host (a PC or the demo board's RP2350) loads the program over SPI and feeds data through FIFOs.
- Start from a working example in [`sw/programs/`](../sw/programs).

![Screen recording of the playground: a message is typed, Run is pressed, engine 1 receives the text and the waveform zooms in to single bits](media/clips/playground-uart.gif)

**Edit and run it now:** open the [serial example in the playground](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#uart), change the program and press Run.

This guide shows how to write a protocol for Chronium. The normative details are
in [isa.md](isa.md), which also cites the test behind each timing statement.
Working examples are in [`sw/programs/`](../sw/programs).

## The model in one paragraph

An engine runs a program in a loop. Each of the three engines has its own
512-word instruction memory: 8 pages of 64 words, addressed by a 9-bit
program counter. A program of up to 64 instructions fits in one page; a
longer one runs on into the next page, and a jump to another page is
`page n` then `jmp` (the assembler's `ljmp`); see "Program memory and pages"
in [isa.md](isa.md). Each instruction takes exactly `1 + delay` **ticks**,
plus any stall ticks, and a tick is `CLKDIV + 1` clocks. You set protocol timing by counting
ticks. Data arrives from the host through the TX FIFO into the output shift
register (OSR), and `OUT` moves bits from the OSR to pins or registers. `IN`
moves bits from pins into the input shift register (ISR), which goes back to
the host through the RX FIFO. **Side-set** changes up to 3 pins (such as a
clock line) in the same tick as any other instruction.

## Assembler

```
python3 -m pemu.asm programs/uart_tx.pasm             # hex words to stdout
python3 -m pemu.asm prog.pasm -o prog.hex
python3 -m pemu.asm --timing programs/uart_tx.pasm    # the tick of every pin write
```

`--timing` lists, for each instruction that can write a pin, its tick
counted from the last wait (or restart), and every decision on data that
can change when a pin is written. `--config autopull,pull_thresh=8` sets the
configuration (shipped programs use the scenarios' own). The table for
every shipped program, checked against the model, is in
[timing-table.md](timing-table.md).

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
label:
    instr operands  [side v]  [delay]
.wrap                   ; loop end (default: last instruction)
.word 0x1234            ; raw instruction word
```

Comments start with `;` or `//`. Numbers are decimal, `0x` hex or `0b`
binary. With `.side_set n`, every instruction must carry a `side` value, and
the delay field shrinks to `5 - n` bits. A program can be up to 512
instructions long.

### Instructions

| Syntax | Effect |
|--------|--------|
| `jmp [cond,] target` | cond: `!x`, `x--`, `!y`, `y--`, `x!=y`, `pin`, `!osre`; target in the same 64-word page |
| `ljmp [cond,] target` | `page n` + `jmp`: a jump to any of the 512 words, one extra tick |
| `wait <0\|1> gpio <n> [timeout]` | wait for absolute pin n (0-15) to reach the level |
| `wait <0\|1> pin <n> [timeout]` | wait for pin IN_BASE + n (n = 0-15, mod 16) |
| `wait <0\|1> edge <n> [timeout]` | wait for a transition to the level on IN_BASE + n (n = 0-7) |
| `wait any edge <n> [timeout]` | wait for any change of IN_BASE + n from the level first seen |
| `wait <0\|1> flag <n> [timeout]` | wait for event flag n (waiting for 1 also clears it) |
| `in <src>, <1-16>` | src: `pins x y null crc time isr osr` |
| `out <dst>, <1-16>` | dst: `pins x y null pindirs pc isr` |
| `push [iffull] [block\|noblock]` | ISR to the RX FIFO |
| `pull [ifempty] [block\|noblock]` | TX FIFO to the OSR |
| `mov <dst>, [~\|::]<src>` | dst: `pins x y crc pindirs pc isr osr`; `~` inverts, `::` bit-reverses |
| `mov pins, <src> late` | like `mov pins`, but the pins change half a clock later (10 ns resolution at 50 MHz) |
| `mov x, x + <src>` / `mov y, y + <src>` | add, modulo 2^16 |
| `mov crc, crc swap` | exchange the two 16-bit halves of the CRC register |
| `set <dst>, <0-31>` | dst: `pins x y pindirs` |
| `set flag, <n>` / `clr flag, <n>` | raise or clear event flag n |
| `skip <cond>` | cancel the next instruction if cond holds; it still takes its ticks |
| `wake <cond>` | the next `wait` also ends when cond holds |
| `page <0-7>` | the next instruction's jump goes to that page |
| `mput mac.<cmd>, <x\|y\|time\|isr>` | give the shared MAC a command (isa.md section 8) |
| `mget <x\|y\|isr\|osr>, mac.<result>` | read a MAC result |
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
`X = 7`. Every low and high run on the pin is a whole number of bit times
(`sw/pemu/scenarios.py:uart_tx_timing`, run on the model and on the RTL).

## Host side

The host writes registers over SPI (see the register map in
[isa.md](isa.md)). From Python, `pemu.host` builds the register writes
(run from the repository root with `export PYTHONPATH=$PWD/sw`):

```python
from pemu import assemble_file, EngineConfig, load_writes, config_writes, ctrl

prog = assemble_file("sw/programs/uart_tx.pasm")
cfg = EngineConfig(clkdiv=53, out_base=12, set_base=12, set_count=1, out_right=True, x=7)
writes = load_writes(0, prog) + config_writes(0, prog, 0, cfg)
writes += [(0x66, 1 << 12),                       # PIN_SET: TX idles high
           (0x60, ctrl(enable=1, restart=1))]     # start engine 0
```

Run them on the cycle-exact model and watch the pin (`uo_out[4]` is engine
pin 12):

```python
from pemu import Core
chip = Core(); chip.reset()
for addr, value in writes + [(0x4F, ord("H"))]:   # 0x4F: engine 0's TX FIFO
    chip.clock(we=True, addr=addr, wdata=value)
pin = []
for _ in range(432 * 11):                         # 432 clocks per bit at CLKDIV 53
    chip.clock(); pin.append(chip.outputs()[2] >> 4 & 1)
start = pin.index(0)                              # the start bit's falling edge
print("".join(str(b) for b in pin[start + 216::432][:10]))   # 0000100101: start, 0x48 LSB first, stop
```

[`sw/hello_uart.py`](../sw/hello_uart.py) decodes the bits back to text.

On the Tiny Tapeout demo board, `sw/ttboard/mkprograms.py` turns these
writes into a data file that `sw/ttboard/chronium.py` loads over
bit-banged SPI from MicroPython ([tt-demoboard.md](tt-demoboard.md)).

### SPI timing requirements

| Signal interval | Minimum (core clocks) |
|-----------------|----------------------:|
| SCK high | 4 |
| SCK low | 4 |
| `CS_N` high between frames | 1 |

Use SPI mode 0, MSB first, at up to `clk / 8`. Check both SCK pulse widths
when using an uneven duty cycle. Hold `CS_N` low through the final SCK falling
edge of each frame. See the [SPI timing requirements in the ISA](isa.md#spi-timing-requirements)
for how the core samples these signals and the tests that check them.

## Tips

- **Count ticks per bit first**, then choose `CLKDIV`. Make every path
  through the loop take the same number of ticks; each instruction takes
  exactly `1 + delay` ticks plus any stalls (isa.md 2.1).
- **Wrap is free.** `.wrap` costs no cycles, so use it instead of a trailing
  `jmp`.
- **Branch on data** with `out x, 1` followed by `jmp !x, ...`.
- **Compare and branch on anything:** `skip <cond>` then `jmp`.
  A cancelled instruction still takes its tick, so both outcomes take the
  same time: `skip x>=y` + `jmp short` classifies a measured pulse in two
  ticks either way.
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
- **The three engines** can cooperate through event flags (`set flag` and
  `wait 1 flag`), for example one engine receiving while another answers.
- **Loopback mode** (`CTRL.LOOPBACK`) connects the engines to each other's
  outputs, so you can test a protocol pair entirely on-chip.
- **Bursts at wire speed:** put the data in the packet RAM (`RAM_ADDR`,
  `RAM_DATA`) and start the engine's DMA channel (`DMAn_ADDR` and
  `DMAn_COUNT`, or the one-word form `DMA0`/`DMA1` for words 0-127). The
  DMA keeps the TX FIFO full, or empties the RX FIFO into the RAM, with no
  host traffic. `eth_tx` and `eth_rx` work this way.
- **Half-clock timing:** `mov pins, x late` places an edge between two clock
  edges (`test/test.py:test_a7_early_to_late`). `eth_tx` uses it for 50 ns
  half bits from a 50 MHz clock (`sw/pemu/scenarios.py:eth_tx`).
- **Continuous capture:** a DMA `COUNT` of 0x7FF (255 in the one-word form)
  never runs out: the channel writes the packet RAM as a ring buffer and the
  host follows `ADDR` (`usb_ls_rx` sniffing works this way).
- **Differential outputs:** set `PINCFG.DIFF` and every write the engine
  makes to `OUT_BASE` also goes, inverted, to `OUT_BASE + 1` (mod 16), with
  the same direction. Choose bases 0–13 for two output wires or 0–6 if
  both wires must also release. Other engines and the host can still
  write the mirror pin.
- **Re-lock on every edge:** a receiver that runs `wait any edge` before
  each sample never drifts, however far apart the two clocks are. Restart
  the wait a fixed number of clocks after each edge to skip transitions you
  don't want (see `eth_rx.pasm`).
- **Let the line decoder find the bits:** with `LINECFG.EN`, an engine's
  pins 12-14 become the decoded bit, a bit clock and an event line (NRZ,
  NRZI, Manchester or biphase-mark, with destuffing), so a receiver is
  `wait any edge 1` + `in pins, 1` (isa.md 2.6; `usb_fs_rx.pasm`).
- **Each engine has its own 512-word memory.**
  `load_writes(engine, prog)` selects it through `IMEM_SEL` (engine 0, 1 or
  2); `load_writes("both", prog)` loads the same program into engines 0 and 1
  in one pass (two UARTs, say), and a list such as `[0, 1, 2]` loads it into
  each. A program longer than 64 words goes at origin 0, written page by
  page through `IMEM_PAGE`. The memories power up with arbitrary contents:
  write before use.
- **Short programs are relocatable.** Jump targets are relative to `ORIGIN`
  (a multiple of 4, an offset within the 64-word page), so the same machine
  code works at any origin, and an engine can hold two short programs and
  switch between them by rewriting `PROG`.

## Example programs

| Program | What it shows |
|---------|---------------|
| `uart_tx.pasm`, `uart_rx.pasm` | basic timing, framing-error flag |
| `spi_master.pasm` | side-set clock, autopush/autopull, 4 instructions; MISO sampled on the falling edge (the input synchronizer's 2-clock delay), SCK held high while the RX FIFO is full |
| `i2c_master.pasm` | open drain, clock stretching, repeated START, bus-timeout trap |
| `i2c_stream.pasm` | the same bus as fixed-rate symbols planned by the host (`sw/pemu/i2c_stream.py`): no data-dependent branch, but the timing tool flags it: it waits on SCL, which it drives from the data |
| `ws2812.pasm` | sub-microsecond pulse timing |
| `sd_cmd.pasm` | CRC unit generating SD-card CRC7 on the fly |
| `edge_stamp.pasm` | edge waits plus TIME capture (logic analyser) |
| `usb_ls_tx.pasm` | USB low-speed packets at 1.515 Mbit/s (33 clocks per bit at 50 MHz, +1.0%; USB allows ±1.5%; `sw/pemu/scenarios.py:usb_ls_tx`) |
| `eth_tx.pasm`, `eth_rx.pasm` | 10BASE-T Ethernet: Manchester, link pulses, SFD hunt, DMA ([ethernet.md](ethernet.md)) |
| `eth_tx_fcs.pasm`, `eth_rx_fcs.pasm` | the Ethernet FCS generated and checked on chip with the 32-bit CRC |
| `usb_ls_rx.pasm` | USB low-speed receiver/sniffer: re-sync on every edge, timeout-driven sampling, ring DMA |
| `usb_fs_rx.pasm`, `eth_rx_line.pasm`, `can_rx_line.pasm` | receivers built on the line decoder |
| `onewire.pasm` | 1-Wire master: open drain, one slot loop for reads and writes |
| `nec_ir.pasm` | NEC infrared remote decoder: timing by sampling, timeout trap drops cut-off frames |
| `ps2_host.pasm` | PS/2 host, both directions: device-driven clock; waits for "clock or host data" with `wake` |
| `swd.pasm` | ARM Serial Wire Debug as a general half-duplex shifter ([`swdhost.py`](../sw/pemu/swdhost.py)) |
| `can_tx.pasm` | CAN transmitter: arbitration by read-back, timeout as bus-idle detector |
| `can_rx.pasm` | CAN receiver that checks the CRC and acknowledges frames: add, skip, the OSR count as a counter, constant-time paths |
| `spi_device.pasm` | the chip as an SPI peripheral (an emulated sensor); `wake pin` drops a transfer the controller cuts short |
| `quadrature.pasm` | rotary encoder decoder; four states, each waits on one input with `wake` on the other; X is the position |
| `dht22.pasm` | DHT22 temperature/humidity sensor; pulses timed with `mov x, ~time` / `mov x, x + time`, classified with `skip` |
| `dmx_rx.pasm` | DMX512 lighting fixture: break detection by timeout, keeps M channels from address N |
| `autobaud.pasm` | UART at an unknown baud rate: times a 0x55 sync byte, then receives at the measured rate (below) |

The full catalogue, with program sizes, is in [new-protocols.md](new-protocols.md).

## Autobaud as a program: what the chip was not designed for

The engines have no baud-rate detector. [`autobaud.pasm`](../sw/programs/autobaud.pasm)
(56 words, one page, CLKDIV 0) adds one in firmware. The sender first
sends 0x55, as a LIN sync field does. The program times two of its falling
edges, at the start bit and at data bit 7, which are 8 bit times apart. It pushes the
bit period T, in clocks, as the first RX word. It then receives every
following byte at that rate.

- **Measuring.** Each edge ends a `wait 0/1 pin` and the next instruction
  reads `TIME`, so every edge is timed to one clock (20 ns at 50 MHz). T
  is round(D / 8), where D is the 8-bit span. The division is `in null, 3`
  with `IN_RIGHT`, the same shift the receiver needs anyway. `TIME` has
  16 bits, so D wraps below about 6 kbaud. The program undoes the wrap
  with the start-bit width T1, which always fits:
  T = T1 + floor((D - 8 T1 + 4) / 8). It adds a bias of 0x8000 so the
  shift stays unsigned, and takes the bias off again through OSR.
- **Receiving.** Y holds P = T - 5. Each bit is
  `mov x, y` / `jmp x--` (P + 1 ticks) / `in pins, 1` / `out null, 1` /
  `jmp !osre`, which is exactly T ticks. The OSR count counts the 8 bits,
  so X and Y stay free. After the start edge, a delay of P/2 + 4 ticks
  followed by one full bit puts the first sample 1.5 T after the edge.

**Measured on the model** (`python3 -m pemu.autobaud matrix`, 720 cases):

- **Rates and conditions.** 20 rates from 1200 baud to 4.5 Mbaud. Sender
  rate error of -2 %, 0 and +2 %. Edge jitter of none, ±1 clock and ±2 %
  of T. Data sent back-to-back after the sync byte, and after a pause of
  one character. Two seeds each, with a random sub-clock phase.
- **Every byte is received.**
- **Period accuracy.** The reported period is always within
  0.5 + (1 + 2 × jitter) / 8 clocks of the sender's real period. Up to
  115,200 baud that is within 0.12 % with no jitter or ±1 clock of jitter,
  and within 0.47 % with ±2 % jitter. At 4 Mbaud it is 0.5 clock, or 4 %.
- **Sample position.** Measured from the sender's jitter-free bit edges,
  every sample up to 115,200 baud is at least 44 % of a bit from either
  edge (49 % without jitter). Above that, rounding the period to whole
  clocks moves the later samples off centre, down to 6.9 % at 4 Mbaud
  with ±1 clock of jitter.

The RTL runs 8 of these cases in cocotb (`test/test_autobaud_rtl.py`):
1200 baud to 4.7 Mbaud. Its words equal the model's.

The ceiling sweep (`python3 -m pemu.autobaud ceiling`, bit times 8 to 20
clocks in steps of 0.1, 8 seeds) finds these limits. Each is set by an
instruction count:

| Condition | Every case passes for | Limit set by |
|---|---|---|
| Data right after sync, no jitter | T ≥ 10.5 clocks (4.7 Mbaud) | The next start bit arrives 2 T after the sync byte's last falling edge. 21 ticks of arithmetic and frame setup must fit before it. |
| One-character pause after sync | T ≥ 10.5 clocks. Below that, only near whole-clock periods: failures at 10.4, 9.4-9.5 and 8.4-8.7. | The bit period is a whole number of ticks (`jmp x--` counts 1 tick). Rounding by up to 0.5 clock per bit adds up over 8.5 bits. |
| Edge jitter ±1 clock | T ≥ 12.7 clocks (3.9 Mbaud) | The same rounding, plus the jitter |
| Slowest | T ≤ 65,540 clocks (763 baud at 50 MHz) | P = T - 5 must fit in the 16-bit Y. 770 baud passes (`sw/tests/test_autobaud.py:test_slowest_rate_770_baud`). The wrap fix also needs the start bit within 4,096 clocks of T. |

The firmware has these limits:

- **No stop-bit check.** The stop bit is not sampled, so a framing error is
  not reported. A line held low gives one 0x00 byte, and the program then
  waits for the line to go high.
- **No break detection.** A LIN break (13 bits or more low) is out of
  scope: the program expects 0x55 on an idle line.
- **One measurement.** To measure a new rate, restart the engine.

## Appendix: Chronium compared with RP2040 PIO and TI PRU

Chronium's engine is derived from RP2040 PIO (instruction format, side-set,
shift registers, wrap; isa.md, Overview). What it adds is aimed at robust
protocols and at being verifiable:

- **Wait timeouts with a trap vector.** `wait 1 pin 1 timeout` jumps to a
  handler if the condition never comes, so a hung I2C bus, a missing 1-Wire
  device or an idle line is handled in firmware without host polling. PIO
  waits forever.
- **CRC unit.** A left-justified Galois LFSR with any polynomial up to 32
  bits (CRC-5/7/15/16, and the Ethernet CRC-32) is fed by `IN`/`OUT` bit by
  bit. The SD-card example appends CRC7 in real time.
- **Edge waits and a timestamp counter.** `wait 1 edge n` and `in time, 16`
  make a logic analyser or pulse measurer in four instructions.
- **Wire-speed packet engine.** A 1,024-word packet RAM with a DMA channel
  per engine feeds the engines up to one word per clock
  (`sw/tests/test_spec_clarifications.py:test_08_host_dma_write_in_a_transfer_clock_keeps_the_transfer`),
  so a 10 Mbit/s
  frame never waits for the slow host link. PIO's FIFOs need a CPU or DMA
  outside the block.
- **Receive line decoders.** Clock recovery, NRZ/NRZI/Manchester/biphase
  decoding and destuffing in hardware, one per engine.
- **Half-clock output timing.** `mov pins, x late` moves an edge to the
  falling clock edge. That is how a 50 MHz chip sends 10BASE-T bits with
  two exact 50 ns halves (`sw/pemu/scenarios.py:eth_tx`).
- **Differential pairs and any-edge waits.** `PINCFG.DIFF` drives a pair from
  one bit (10BASE-T, RS-485), and `wait any edge` re-locks a receiver's
  timing on every transition, which is how `eth_rx` decodes Manchester at
  only 5 samples per bit (`sw/pemu/scenarios.py:eth_rx`, `eth_rx_drift`).
- **Constant-time conditionals.** `skip <cond>` cancels the next
  instruction, but the cancelled instruction still takes its tick and drives
  its side-set, so both outcomes of a branch take the same time. PIO's
  conditional jumps are also single-cycle, but have far fewer conditions;
  Chronium's include X < Y, X == Y, FIFO levels and any event flag.
- **Wait for either of two events.** `wake txdata` + `wait 0 pin 1`
  ends on whichever comes first: a device starting to talk or the host
  having something to send.
- **Safe power-up.** `ui_in[7]` held high during reset (and for two
  clocks after) starts the dedicated outputs high, the idle level of UART
  and CAN.
- **On-chip loopback.** One engine can drive a protocol while another
  receives it, with no external wiring. The demo-board self-tests (UART and
  Ethernet) use this.
- **Debuggable.** Single-step, readable PC/X/Y/ISR/OSR/status, sticky
  overflow and timeout flags.
- **Lossless host reads.** A FIFO word is only consumed once all 16 bits
  have reached the host.
- **Small.** Three 16-bit engines, the packet RAM and the MAC fit in an
  8x4-tile Tiny Tapeout slot. PRU is a full 32-bit RISC core.
