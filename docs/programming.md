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

`--timing` runs [`sw/pemu/timing.py`](../sw/pemu/timing.py). `--help` lists
only the plain assembler options.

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

| Side-set bits | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| Largest delay | 31 | 15 | 7 | 3 |

Points that are easy to miss:

- A restarted engine starts at word 0 of the program, not at `.wrap_target`.
- `set` takes a number from 0 to 31 or a `.define`. It does not take a label.
- The assembler has no expressions. A `.define` names one number, so `[H-2]` or `set x, N+1` is an error.
- Flag writes need a comma: `set flag, 2` and `clr flag, 2`. Flag tests take none: `wait 1 flag 2`, `skip flag 2`.
- `push` and `pull` block unless you write `noblock`.
- There is no `.org` or alignment directive. Pad with `nop` to place code at the start of a page.
- `jmp` to a label works only inside the jump's own 64-word page. `ljmp [cond,] label` reaches any word.
- `ljmp` is two instructions, `page` then `jmp`. A `skip` before it cancels only the `page`, so the `jmp` lands in the current page. Skip over a short `jmp` to the `ljmp` instead.
- A constant wider than 5 bits is built in the ISR, with autopush off. Use `set x, k` then `in x, 5` for each 5-bit piece, most significant first, then `mov x, isr`.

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

The format on the wire is asynchronous serial, usually just called UART.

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

One bit is 8 ticks, so `CLKDIV = clk / (8 * baud) - 1`. At 50 MHz and
115,200 baud that is 53.25. Round to the nearest whole number. CLKDIV 53
gives 432 clocks per bit, 0.47 % fast, which a UART receiver accepts.
Check the rounding error against your protocol's tolerance. The host configures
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

## Test bench

A program's test drives the chip through a **bench** object. `ModelBench`
([`sw/pemu/bench.py`](../sw/pemu/bench.py)) runs the cycle-exact model.
`RtlBench` ([`test/rtl_bench.py`](../test/rtl_bench.py)) runs the RTL under
cocotb and sends every host access over SPI. Both offer the same async
calls, so one test runs on both.

```python
import asyncio
import os

from pemu import EngineConfig, assemble_file
from pemu.bench import ModelBench
from pemu.sigrok import Trace

HERE = os.path.dirname(os.path.abspath(__file__))   # find files next to this one
TX = 8                                              # engine pin 8 = uo_out[0]


async def wait_idle(bench, engine, pull_pc=0):
    """Until the TX FIFO is empty and the engine is stalled at its pull."""
    while True:
        s = await bench.status(engine)
        pc = (s & 31) | (s >> 15) << 5              # STATUS splits the PC
        if (s >> 5) & 7 == 0 and (s >> 11) & 1 and pc == pull_pc:
            return
        await bench.run(100)


async def main(bench):
    await bench.reset(strap=1)                      # optional: TX high from clock 0
    prog = assemble_file(os.path.join(HERE, "uart_tx.pasm"))
    cfg = EngineConfig(clkdiv=53, out_base=TX, set_base=TX, set_count=1,
                       out_right=True, x=7)
    await bench.setup(0, prog, 0, cfg)              # load and configure engine 0
    await bench.start(1 << 0)                       # enable and restart engine 0
    await bench.send(0, list(b"Hello"))             # one byte per word, waits for room
    await wait_idle(bench, 0)                       # the last stop bit has begun
    await bench.run(432)                            # and has ended


b = ModelBench()
trace = b.monitor(Trace(b))
asyncio.run(main(b))
```

It expects the worked example above saved as `uart_tx.pasm` next to the
test file. Run it with `sw/` on `PYTHONPATH`. The test
`sw/tests/test_bench_api.py:test_programming_md_bench_example` runs this
example and decodes the bytes.

**Calls.** Every call is `await`ed except the last three rows.

| Call | What it does |
|---|---|
| `reset(strap=1)` | Resets the chip again with the reset strap, so pins 8-14 start high (below) |
| `setup(engine, prog, origin, cfg)` | Loads a program and writes the engine's configuration |
| `start(mask)` | Enables and restarts the engines in `mask` on one clock |
| `write(addr, value)` | One register write |
| `read(addr, pop=True)` | One register read. `pop=False` leaves a FIFO word in place. |
| `push(engine, word)` | One write to the TX FIFO. The word is lost if the FIFO is full. |
| `send(engine, words, polls=100_000)` | Pushes each word, reading `STATUS` until there is room |
| `status(engine)` | Reads `STATUS` |
| `pop(engine)`, `drain(engine, n)` | Reads one RX FIFO word, or waits for n of them |
| `ram_write(addr, words)`, `dma(channel, addr, count)` | Fills the packet RAM and starts a DMA channel |
| `flags()`, `flag_set(mask)`, `flag_clr(mask)` | Reads or changes the event flags |
| `run(n)`, `run_until(cond, limit)` | Lets n clocks pass, or clocks until `cond()` is true |
| `cycles` | The clocks run so far |
| `monitor(dev)` | Attaches a recorder, such as `Trace`, that sees the pins every clock |
| `gpio(dev)`, `ui(dev, bit)` | Attaches a device model to pins 0-7 or to one `ui_in` bit |

`EngineConfig` fields map to the engine registers in isa.md section 4:
`clkdiv`, `out_base`, `out_count`, `set_base`, `set_count`, `side_base`,
`in_base`, `jmp_pin`, `diff`, `in_right`, `out_right`, `autopush`,
`autopull`, `push_thresh`, `pull_thresh`, the `crc_*` fields, `timeout`,
`x` and `y`. [`sw/pemu/host.py`](../sw/pemu/host.py) shows the packing.

**Time.** Clocks pass only while your code awaits a bench call. A call
returns after its own clocks have run. So `send()` can return while words
still wait in the FIFO. A test that must see the last bit on the wire waits
for it, as `wait_idle` does above.

| Call | Model bench | RTL bench |
|---|---|---|
| `write` | 1 clock | 204 clocks, one SPI frame at clk/8 |
| `read` | 3 clocks | 204 clocks |
| `run(n)` | n clocks | n clocks |

The engines run the same on both benches. Only the gaps between host
accesses differ. A program that needs a word from the host at a fixed time
should get it from the FIFO or the packet RAM well before then. A test may
call `run(n)` at any point, for example to hold idle levels before the first
message. The model runs about 60,000 clocks per second on a laptop.

**The TX FIFO holds 4 words.** A push into a full TX FIFO is lost. The only
record is the sticky `TX_OVERFLOW` bit, `STATUS[14]`. Use `send()`, which
reads `STATUS` before each push and pushes only when there is room. A
`STATUS` read changes nothing on the chip.

`send()` gives up after 100,000 `STATUS` reads for one word. That is about
300,000 clocks on the model bench. A slow protocol may take longer than that
to free a FIFO slot. Pass a larger `polls`, or write your own loop with
`run()` between reads.

**When is the last word out?** `STATUS` has no single "idle" bit. Test three
fields together, as `wait_idle` does above:

| Field | Bits | Idle value |
|---|---|---|
| TX level | `[7:5]` | 0 |
| `STALLED` | `[11]` | 1: the last tick stalled |
| PC | `[4:0]`, with `[15]` as PC bit 5 | the word of the `pull` that waits |

The PC counts from `ORIGIN`, so it is the word's index in the assembled
program. During an instruction's delay ticks the PC already shows the next
instruction. A delay tick also clears `STALLED`. The three fields agree only
once the engine is stalled at the `pull`.

**The trace.** `Trace` records one integer per clock. Its bits are:

| Bits | Signal |
|---|---|
| 0-7 | The `uio` wires, after the devices. A released pin reads 1, pulled up. |
| 8-14 | `uo_out[0]` to `uo_out[6]`, engine pins 8-14 |
| 15 | `ui_in[7]` |
| 16-23 | `ui_in` as the devices drive it |

So engine pin p is `(sample >> p) & 1` for p from 0 to 14. Released `uio`
pins show as 1, which is why an unused low byte reads `0xff`. The trace holds
every clock, so the run's end is `len(trace.samples)`, not the last edge.

**The reset strap.** Pins 8-14 come out of reset at the level of `ui_in[7]`
(isa.md section 1). Both benches hold it low, so these pins start low. A
test that needs them high from clock 0, such as an idle-high chip select,
calls `await bench.reset(strap=1)` first. The bench then resets the chip
again with `ui_in[7]` high. The reset clocks are not counted or recorded.
The call is refused after the first clock.

`reset(strap=1)` works the same on `ModelBench`, on `RtlBench` and in the
stranger RTL harness ([`test/test_stranger_rtl.py`](../test/test_stranger_rtl.py)),
which also resets its lockstep model with the strap.
`test/test.py:test_bench_reset_strap_model_and_rtl` checks that the model
and the RTL show the same pins from clock 0. The call was added on
15 Dec 2026, after the blind rounds. No earlier hand-in uses it, and no
earlier result changes.

## Tips

- **Count ticks per bit first**, then choose `CLKDIV`. Make every path
  through the loop take the same number of ticks; each instruction takes
  exactly `1 + delay` ticks plus any stalls (isa.md 2.1).
- **Wrap is free.** `.wrap` costs no cycles, so use it instead of a trailing
  `jmp`.
- **Lookup tables live in the packet RAM, and firmware can fill them.**
  The multiply-accumulate unit gives one engine a port into the 1,024-word
  packet RAM (isa.md 8). The host makes that engine the owner once, by
  writing its number with EN set to `MAC_CTRL` (0x7A), for example
  `write(0x7A, 0 | 4)` for engine 0. The engine then writes with
  `mput mac.pw, x` (pointer) and `mput mac.wr, y` (`RAM[PW] <- y`, `PW += 1`,
  2 clocks), and reads with `mput mac.rd, x` then `mget y, mac.rdq`
  (2 clocks). So a CRC step table, a symbol table or a modulo table can be
  built by the firmware at start-up, before the signal, with a loop and
  `mov x, x + y`. In the project's blind rounds, a table the host computes
  from the spec and writes into the RAM counts as host help; one the engine
  builds itself does not. The unit is the RAM's last user (host, then DMA,
  then the unit), so DMA traffic can delay a read by a few clocks.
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
  outputs start high instead of low. In a test, `bench.reset(strap=1)`
  does this ("Test bench", above).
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
