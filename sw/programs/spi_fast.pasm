.program spi_fast
; SPI controller at the chip's top speed: mode 0, MSB first, one SCK period
; = 2 ticks, so SCK = 25 MHz at 50 MHz (CLKDIV = 0). Written after
; sign-off, to measure the edge of what fits (docs/new-protocols.md).
;
; Writes are exact: MOSI changes with the falling edge, one clock (20 ns)
; of setup and of hold around the rising edge.
; Reads lag: a MISO bit reaches the engine through the device's
; clock-to-output delay and the 2-flop input synchronizer, so the sample
; taken at rising edge k holds the bit the device sent for edge k - 2. The
; lag is fixed while the loop delay (pads + board + device output) is
; under about one SCK period (40 ns): the host clocks one extra byte and
; drops the first 2 bits it receives (sw/pemu/more/limits.py). A stall
; would break that fixed lag, so a read must not stall: feed it from the
; packet RAM by DMA in both directions (one DMA burst per transfer).
; spi_master (4 ticks per SCK period) reads with no lag at any CLKDIV.
; Config: out_base = MOSI, in_base = MISO, side_base = SCK, autopull and
; autopush with both thresholds 8, shift left (bytes in bits [15:8] out,
; right-aligned in).
.side_set 1
.wrap_target
    out pins, 1     side 0      ; SCK falls, MOSI changes
    in pins, 1      side 1      ; SCK rises: the device samples MOSI
.wrap
