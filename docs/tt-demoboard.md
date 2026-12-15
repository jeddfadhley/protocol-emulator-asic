# Using Chronium on the Tiny Tapeout demo board

**Status: not yet run on a real demo board.** The loader is tested in
CPython against a fake Tiny Tapeout SDK and the reference model, with the
SPI bit-banged through the same pins
([`sw/tests/test_ttboard_loader.py`](../sw/tests/test_ttboard_loader.py)).
That test does not cover the real SDK, real GPIO timing or the RTL SPI
slave (the RTL SPI slave is covered by `test/test.py`).
The same bring-up ladder, driven from a Mac through the FPGA bridge, has
passed on a Basys 3 FPGA running the lock RTL: 11 of 11 runs and a 10-minute
soak of 168 runs with no failure, off-record
([15 December](../test/board/2026-12-15-bringup/README.md)). That was not
the demo board.

## What you need

- The Tiny Tapeout demo board (RP2350B) with the Tiny Tapeout MicroPython
  SDK, [`tt-micropython-firmware`](https://github.com/TinyTapeout/tt-micropython-firmware)
  (v3.1.2 was the latest release on 4 Dec 2026).
- All input DIP switches off, and nothing plugged into the input Pmod
  header that drives `ui_in[4:6]`. The RP2350 drives those pins as the host
  link.
- Two files from this repository, copied to the board:

```
python3 sw/ttboard/mkprograms.py        # only needed after changing a program
mpremote cp sw/ttboard/chronium.py sw/ttboard/chronium_programs.py :
```

## Run the UART demo

No wiring is needed. At the board's MicroPython prompt:

```python
import chronium
chronium.hello()            # prints  UART: b'Hello from Chronium\r\n'
```

`hello()` selects the design, starts the clock, resets the chip, loads the
`HELLO` program and sends the text at 115200 baud 8N1 on `uo_out[4]`. It
then reads the text back on the RP2350's UART1. On demo board v3,
`uo_out[4]` is GPIO37 (UART1 RX) and `ui_in[3]` is GPIO20 (UART1 TX)
(the SDK's `gpio_map_dbv3.py`). The baud rate is 115,741 (CLKDIV 53, +0.5%;
`sw/board/gen_demos.py`).

## What the loader does

`chronium.Board()` ([`sw/ttboard/chronium.py`](../sw/ttboard/chronium.py)):

1. Sets the SDK to `RPMode.ASIC_RP_CONTROL`, so the RP2350 drives `ui_in`.
2. Holds reset and stops the project clock.
3. Enables `tt_um_jeddfadhley_protocol_emu` through the project mux. While
   it does this it turns off the SDK's per-project config callback, which
   could release reset or start a clock of its own.
4. Sets `uio_oe_pico` to 0, so the RP2350 never drives a `uio` pin that the
   chip may drive.
5. Gives 10 clock pulses with `CS_N` high and `ui_in[7]` low. `ui_in[7]` is
   a reset strap (`info.yaml`).
6. Releases reset and starts the 50 MHz clock.

`Chronium.load(name)` then sends the program from `chronium_programs.py` as
SPI bursts. It first clears what the previous program left: engines, MAC
and all three DMA channels stopped, FIFOs flushed, flags cleared, `PIN_OE`
0, and the new program's idle output levels set before any driver is
enabled. It then writes the program and engine registers and fills the
packet RAM if the program uses it. One CTRL write restarts the engines on
the same clock; engine 2, if used, is enabled by a CTRL2 write right after.
The loader reads CTRL and CTRL2 back and raises an error if the program did
not start.

## Pins and Pmods

The host link is SPI mode 0, MSB first (`docs/isa.md` section 4). The
RP2350 bit-bangs it on these pins:

| Signal | Chip pin | Demo board header | RP2350 GPIO |
|--------|----------|-------------------|-------------|
| `CS_N` | `ui_in[4]` | input Pmod | 21 |
| `SCK` | `ui_in[5]` | input Pmod | 22 |
| `MOSI` | `ui_in[6]` | input Pmod | 23 |
| `MISO` | `uo_out[7]` | output Pmod | 40 |

The GPIO numbers come from the SDK's `gpio_map_dbv3.py`
(`ui_in[n]` = GPIO 17+n, `uo_out[n]` = GPIO 33+n). The chip needs SCK at
most clk / 8. MicroPython bit-banging is far slower than that.

The other pins are free for programs:

| Header | Chip pins | Used by the demos |
|--------|-----------|-------------------|
| Input Pmod | `ui_in[0:3]`, `ui_in[7]` (IN8-IN11, IN15) | `ui_in[3]` UART RX, `ui_in[0]` Ethernet RX |
| Output Pmod | `uo_out[0:6]` (OUT8-OUT14) | `uo_out[4]` UART TX, wired to the RP2350 |
| Bidirectional Pmod | `uio[0:7]` (GPIO0-7) | VGA, audio, Ethernet TX |

`uo_out[7]` carries MISO, so the VGA demo uses the bidirectional header and
not the output header. A TinyVGA Pmod plugged into the bidirectional header
gets the same pin order. Pull-ups, transceivers and line drivers for CAN,
RS-485, USB or Ethernet go on a Pmod. The chip pins are 3.3 V digital.

## The demo programs

`chronium_programs.py` holds these programs:

| Name | What it does | Hardware |
|------|--------------|----------|
| `HELLO` | Sends 115200 8N1 on `uo_out[4]` with `uart_write(text)` | None: the RP2350 reads it |
| `LOOPBACK` | Engine 0 sends UART and engine 1 receives it on-chip | None |
| `VGA` | 640x480 at 60 Hz, a 64x32 picture from the packet RAM | TinyVGA Pmod on the bidirectional header |
| `MUSIC` | A tune played from the packet RAM, with no host help | TT Audio Pmod on the bidirectional header (audio on `uio[7]`), or a piezo on `uio[7]` through 1 kOhm |

```python
chip = chronium.Chronium()
chip.load("VGA")
chip.ram_write(0, words)     # your own picture: 128 words, 4 per row
chip.load("MUSIC")
```

VGA and audio both use the bidirectional header, so use one at a time.

To add your own program, assemble it on the PC and pass the engine settings
as `EngineConfig` fields:

```
python3 sw/ttboard/mkprograms.py --custom MINE \
    --engine 0 sw/programs/uart_tx.pasm clkdiv=53,out_base=12,set_base=12,set_count=1,out_right=1,x=7 \
    --pin-set 0x1000
```

`chronium.py` is the one entry point for selecting, resetting, clocking
and loading. The self-tests, Ethernet, USB and host-driven music in
`sw/board/pemu_board.py` (with `pemu_demos.py`) are built on top of it.
Copy those four files (`chronium.py`, `chronium_programs.py`,
`pemu_board.py`, `pemu_demos.py`), plus `sw/pemu/eth.py` as `pemu_eth.py`
and `sw/pemu/usb.py` as `pemu_usb.py` for the Ethernet and USB self-tests,
and run `pemu_board.bringup()` on the first day with silicon. Without the
last two, bring-up reports Ethernet and USB as SKIPPED, never ALL PASSED.

## First silicon: `bringup()`

`pemu_board.bringup()` is a fault-isolation ladder that needs no wiring. Its stages run in order: 1 SPI link and ID/VERSION (0x5045, 0x0005), 2 register write/readback (X and Y of all three engines), 3 packet RAM (all 1,024 words with 0x0000, 0xFFFF, 0xAAAA, 0x5555 and the address), 4 instruction memory (each engine runs its own 6-word program, which must push its own word; IMEM is write-only), 5 the on-chip self-tests (UART loopback, record/replay, USB, Ethernet).
Each stage prints PASS or FAIL. The ladder stops at the first FAIL and prints a one-line hint, for example `MISO (uo_out[7]) stuck low` or `data bit 3 wrong at every word`.
`bringup(max_mhz=66)` adds stage 6, a clock sweep: it resets the chip at 25, 50, 55, 60 and 66 MHz, runs stages 1-4 and the UART loopback at each, and reports the highest clock that passes. A clock the board cannot make with an exact 50% duty is SKIPPED. The sweep stops at the first failing clock and then returns to 50 MHz.
The ladder is tested against the reference model, with a faulty chip for each of stages 1-4 that must fail at that stage (`sw/tests/test_bringup_ladder.py`). It has not been run on silicon. The real SDK's clock limits are untested.

## Deselect and reselect

When another design is selected, Chronium is powered down and loses every
register, program and RAM word
([competition FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/)).
Call `chip.ensure()` after anything that may have changed the selection,
for example the Commander app or the board's reset button. It does two
checks:

- Is our design still the selected one (`tt.shuttle.enabled`)? If not, it
  selects the design again and resets it.
- Does CTRL still read what the last load left there? A chip that lost its
  state reads 0.

If either check fails, it loads the last program again and returns True.
Selecting the design again also resets the RP2350 pin modes, so open the
board UART again (`chronium.open_board_uart()`) after a reload.

## The clock

The TT demo board can supply 50 MHz (confirmed by the Tiny Tapeout team, Dec 2026). The loader runs the chip at 50 MHz (`clock_project_PWM(50_000_000)`). The
SDK sets the RP2350 system clock to 100 MHz for this: the 12 MHz crystal
through the PLL, divided by 2. The loader checks that the system clock
divides exactly into a 50% duty clock, and stops the clock if it does not.
For a 66 MHz test, use `chronium.Board(clock_hz=66_000_000)`, which gives
a 132 MHz system clock. Gate-level simulation with cell delays passes at
66 MHz on all three corners, but it has untimed SRAM macros, no wire
(interconnect) delays and no setup/hold checks, so it does not show that
the layout meets 66 MHz. Our own timing constraints, with Tiny Tapeout's 5 ns pad
delay estimate, pass at 50 MHz, and at 60 MHz with a 50% duty cycle
(+0.733 ns, slow corner). At 66 MHz they miss by up to 0.8 ns
(falling-edge-to-pad paths), so treat 66 MHz as a test. The PWM clock is 50%
duty at the RP2350 pin; the duty at the tile, after the pad and clock mux, is
not known ([docs/signoff-extra.md](signoff-extra.md)).

The RP2350 drives `ui_in` and `uio_in` with no timing relation to the
project clock. Every one of those pins enters a two-flop synchroniser, so the
negative input hold slack in the sign-off checks (-1.37 ns, slow corner,
for an input that changes right at the clock edge) can only move a change by
one clock. `rst_n` is not synchronised. A release near a clock edge can let
some flip-flops leave reset one clock before others. After reset the engines
are stopped and the SPI slave is idle, so the RTL suggests this is harmless.
A simulation released reset at every 0.1 ns step of the 20 ns clock: 200 of
200 came up correctly on the RTL and on the timed gates
(`test/test_reset_release.py`). Simulation cannot show metastability.

The frequency is only as accurate as the board's crystal. The competition
FAQ reports one demo board measured at +92 ppm, and says other boards will
differ. UART, SPI, I2C, VGA and audio are not affected by this. A UART
receiver tolerates errors of a few percent, and the other protocols carry
their own clock or have no tight limit.

## Ethernet on the demo board

10BASE-T allows each station ±100 ppm. The board clock is a 12 MHz crystal
multiplied by the RP2350's PLL, so its error is the crystal's error. The
one board that was measured ran at +92 ppm, just inside the limit. Nothing
guarantees that another board will be.

- **Works on any board:** the on-chip Ethernet self-test
  (`pemu_board.eth_selftest()`). The sender and receiver share one clock,
  so the clock error cancels.
- **Probably works, but is not to the standard:** a link to a PC on the
  board clock. The receiver test passes 100% of frames with the sender
  100 ppm off and ±4 ns jitter (`docs/ethernet.md`, "Measured
  tolerance"). With a board error of about 90 ppm and a PC error up to
  100 ppm, the two clocks can differ by up to about 190 ppm. That case has
  not been tested.
- **To meet the standard:** stop the RP2350 clock
  (`tt.clock_project_stop()` releases the clock pin) and drive the
  project clock from a 50 MHz oscillator of ±50 ppm or better. Open
  item: where an external clock connects on the demo board is not yet
  checked against its schematic. This has not been tried.

Ethernet also needs an RJ45 jack with magnetics on a Pmod. TD+ and TD-
come from `uio[0]` and `uio[1]` through 33-47 Ohm. RD+ and RD- go through
a comparator into `ui_in[0]` (`docs/info.md`).
