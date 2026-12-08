# Recipes

These are small PEMU assembly routines you can combine into a protocol. Each
example configures engine 0, loads the accompanying `.pasm` file through
`bench.setup`, and runs on the Python model. Use the same register settings
when loading a routine over SPI. See the [programming guide](programming.md)
for assembler syntax and the [ISA](isa.md) for register fields.

The timings assume `CLKDIV = 0` except where specified. At another divider,
multiply the instruction timings by `CLKDIV + 1`. A blocking instruction
adds wait time until its condition is met. The receive line decoder's phase
accumulator runs on the system clock.

Run any demo from the repository root by substituting its directory name in
this command.

```sh
PYTHONPATH=sw python3 -m recipes.dma_tx.demo
```

The [model tests](../sw/tests/test_recipes.py) run these same demos.

## 1. Stream a frame from packet RAM with DMA

Send a frame larger than the TX FIFO without host writes during transmission.

```text
.program dma_tx
bit:
    out pins, 1
    jmp x--, bit
    set flag, 0
done:
    jmp done
```

**Host setup.** On v5, write the packed, MSB-first words through `RAM_ADDR`
and `RAM_DATA`. An SPI burst to `RAM_DATA` (0x69) keeps the SPI port
address fixed while the packet RAM address advances. Keep SCK high and
low for at least four core clocks each, hold `CS_N` low through the final
falling edge, and leave it high for at least one core clock between frames.
Configure the output pin, set `X = 16 × word_count − 1`,
and enable autopull at 16 bits. With the engine stopped and its TX FIFO
empty, write the start address and finite word count to `DMA0_ADDR` and
`DMA0_COUNT` with `DIR = 0`. Wait five system clocks after arming DMA, then
start the engine. The example uses six words at RAM address 200. For an
address and count within the legacy window, `bench.dma` sets both fields in
one write.

**Timing.** With data available, `out` and `jmp` take two clocks per bit, or
32 clocks per word, including across word boundaries. Allowing five clocks
before starting lets an uncontended v5 DMA channel fill all four FIFO slots.
The program raises flag 0 after the final bit cell and holds the final pin
level. DMA count reaches zero once it has queued the final word. Use the
engine's flag if you need to know when that word has gone out.

[Runnable example](../sw/recipes/dma_tx/) ·
[FlexRay and LFAST DMA retries](../stranger/retries/README.md)

## 2. XOR bytes and compute parity with the CRC unit

Accumulate one parity bit per byte bit position, as the Maple bus checksum does.

```text
.program crc_xor
.wrap_target
    pull block
    mov crc, null
    set x, 15
bit:
    out null, 1
    jmp x--, bit
    mov isr, crc
    push block
.wrap
```

**Host setup.** Enable `SHIFT.CRC_OUT` with `CRCPOLY = 0x0100`, the
left-justified encoding of x⁸ + 1. Use MSB-first shifts. Queue two bytes per
TX word, first byte in bits 15–8, and read the result from bits 15–8 of the
RX word. Each single-bit `OUT` feeds the LFSR. After eight steps the existing
byte has rotated back into alignment and the new byte has been XORed into
it. For one parity bit over the block, XOR the eight result bits together.
In a transmitter, keep the accumulator across the frame and use
`mov osr, crc` to put its high byte on the wire, as in
[Maple bus](../stranger/maple_bus/maple_tx.pasm).

**Timing.** The pair takes 37 clocks from the first pull through the push
when neither blocks. Of those, 32 clocks feed and count the 16 input bits.

[Runnable example](../sw/recipes/crc_xor/)

## 3. Manchester encode

Generate a transition in the middle of every transmit bit.

```text
.program manchester
    pull block
bit:
    out x, 1
    mov pins, ~x [2]
    mov pins, x
    jmp !osre, bit
    nop
done:
    jmp done
```

**Host setup.** Configure one output pin and MSB-first output, with the pull
threshold set to 16 and autopull disabled. Queue one 16-bit word in the TX
FIFO. This convention sends 0 as high then low and 1 as low then high. For
the opposite convention, exchange the operands `x` and `~x` in the two
pin writes.

**Timing.** Each half-bit takes three clocks. The first pin write takes
three clocks by itself. The second pin write, branch and next extraction
take three clocks together. After the final bit, the `nop` occupies the
extraction slot and the line holds its last level. The word occupies 96
clocks from the start of its first half-bit through the end of its last.
This routine drives the output in firmware. For reception, the v5-final
line decoder reports the level at the accepted mid-bit edge and can report
a missing-transition event. The [ISA](isa.md#26-receive-line-decoding-v5)
specifies when the selected sample phase delivers either result.

[Runnable example](../sw/recipes/manchester/)

## 4. Bit-stuff a run of ones

Insert a zero after five consecutive ones so a longer run can mark a frame boundary.

```text
.program bit_stuff
.side_set 1
.wrap_target
frame:
    pull block       side 1
    set y, 5         side 1
bit:
    out x, 1         side 0
    mov pins, x      side 0
    skip xodd        side 0
    set y, 6         side 0
    jmp y--, count   side 0
count:
    jmp !y, stuff    side 0
check:
    jmp !osre, more  side 1
    jmp frame        side 1 [4]
more:
    jmp bit          side 1 [4]
stuff:
    set y, 5         side 1 [5]
    nop              side 0
    set pins, 0      side 0 [3]
    jmp check        side 0
.wrap
```

**Host setup.** Map both `OUT_BASE` and `SET_BASE` to the data pin, set
`SET_COUNT = 1`, and map `SIDE_BASE` to the clock pin. Set the clock pin
high initially. Queue a 16-bit MSB-first word with a pull threshold of 16
and autopull disabled. The receiver samples on rising clock edges. For
longer frames, carry `Y` across word refills so a run can cross the FIFO
word boundary. See [HDLC TX](../sw/programs/hdlc_tx.pasm) for that refill
path.

**Timing.** Every wire bit, including an inserted zero, gets six clocks
low and six clocks high on the clock pin. Testing for end of word after
the stuff path ensures a run of five at the very end still produces its
zero. The next word begins after a high phase that also includes pull and
counter setup.

[Runnable example](../sw/recipes/bit_stuff/)

## 5. Send a preamble and sync word

Put a transition pattern and a delimiter directly before the payload.

```text
.program preamble_sync
    wait 1 flag 0
bit:
    out pins, 1 [2]
    jmp x--, bit
    set pins, 0
done:
    jmp done
```

**Host setup.** Use MSB-first output and 16-bit autopull. Set the OUT and
SET bases to the same pin, `SET_COUNT = 1`, and `X = 23` for the example's
24 bits. With the pin initially low, preload `0xAAD5` (preamble `0xAA`,
sync `0xD5`) and `0xC300` (payload `0xC3` in the high byte). Start the
engine and raise flag 0. The flag wait consumes the flag. For a longer
sync word or payload, pack the whole sequence in wire order and set X to
the total bit count minus one.

**Timing.** Each bit takes four clocks. The preamble, sync and example
payload each occupy 32 clocks, with no gap between fields. The program
returns the pin low 96 clocks after the first preamble bit starts.

[Runnable example](../sw/recipes/preamble_sync/)

## 6. Drive and release an open-drain bus

Pull a shared line low, release it, then sample the level another device can drive.

```text
.program open_drain
.wrap_target
    wait 1 flag 0
    set pindirs, 1 [3]
    set pindirs, 0 [3]
    in pins, 1
    push block
.wrap
```

**Host setup.** Choose a bidirectional pin (0–7) with a pull-up. Release
the pin via `PIN_OE` and clear its output latch with `PIN_CLR`. Keep the
latch at zero while using direction to control the wire. Map `SET_BASE`
and `IN_BASE` to that pin and set `SET_COUNT = 1`. Start the engine and
raise flag 0 for each transaction. Read the sampled level from RX FIFO
bit 0. The model's idle bus resolves high through its pull-up.

**Timing.** Drive low for four clocks, then leave four clocks from release
to the sampling instruction. The wait after release allows the pin input's
two synchronizer clocks and time for the line to rise. Increase that delay
if the bus rise time or the other device's response requires it.

[Runnable example](../sw/recipes/open_drain/)

## 7. Receive line-decoded bits into the RX FIFO

Use the v5 line decoder to sample an NRZ byte and assemble it in hardware.

```text
.program line_rx
    wait 0 gpio 9
    wait any edge 1
    set x, 7
bit:
    wait any edge 1
    in pins, 1
    jmp x--, bit
done:
    jmp done
```

**Host setup.** Feed the signal into pin 9 (`ui_in[1]` in the demo), with
an idle high and a low start bit. In the engine's extension bank, set
`BITINC = 4096`, `LINEPH.SAMPLE = 0x80`, and `LINECFG` to NRZ on pin 9.
Write `LINECFG` first with `EN = 0` and then with `EN = 1` so the decoder
has seen the pin's level before decoding. Set `IN_BASE = 12` to read
RX_BIT and wait for the RX_CLK toggle at offset 1. Enable left-shifting
autopush at eight bits. The first toggle after the start edge consumes the
start-bit sample. The next eight toggles supply data, with the received
byte in bits 7–0 of the pushed word. This is a one-byte receiver. For a
protocol that enables line events, branch on RX_EVT (pin 14) before
shifting each bit and handle the event in firmware. For NRZI with SE0
enabled, the first bit after SE0 compares against the idle level
(RX_PIN high, adjusted by `INV`).

**Timing.** The nominal bit time is 16 system clocks and the decoder samples
halfway through the cell. The input passes through the two-clock
synchronizer. The engine sees each decoder toggle on the next clock, and
its `in` runs one clock after that and autopushes on the eighth data bit.

[Runnable example](../sw/recipes/line_rx/)

## 8. Set an exact inter-frame gap

Keep the pin idle for a fixed number of clocks between two transmissions.

```text
.program frame_gap
.wrap_target
    wait 1 flag 0
    set pins, 1 [3]
    set pins, 0 [15]
    set pins, 1 [3]
    set pins, 0
.wrap
```

**Host setup.** Map `SET_BASE` to the TX pin with `SET_COUNT = 1`, leave
the pin low initially, and set `CLKDIV = 2`. Start the engine and raise
flag 0. Here each four-tick pulse stands for a frame. In a protocol, arrange
for the next frame's first pin write to follow the gap instruction
directly, with any required data already available.

**Timing.** A tick is three clocks. The gap runs from the first falling edge
to the next rising edge. `set pins, 0 [15]` takes 16 ticks, so the gap is
48 clocks. The starts are 60 clocks apart, including the first 12-clock pulse. A longer gap can use consecutive
delayed instructions with their tick counts added together.

[Runnable example](../sw/recipes/frame_gap/)
