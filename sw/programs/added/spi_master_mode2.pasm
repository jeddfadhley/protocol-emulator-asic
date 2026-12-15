.program spi_master_mode2
; SPI master, mode 2 (CPOL = 1, CPHA = 0), MSB first: spi_master (mode 0)
; with SCK inverted. SCK idles high; the device samples MOSI on the falling
; edge and changes MISO on the rising edge. SCK period = 4 ticks (2 high,
; 2 low), at any CLKDIV including 0.
; Config: as spi_master (out_base = MOSI, in_base = MISO, side_base = SCK,
; autopull + autopush, both thresholds = bits per word, shift left). Set
; the SCK pin high (PIN_SET) before enabling its output.
;
; MISO is sampled on the rising edge that ends each bit: the device has
; 4 * (CLKDIV + 1) - 2 clocks from the rising edge that asks for a bit to
; that bit reaching the chip's pin, as in spi_master. While the RX FIFO is
; full the engine holds SCK low, so a stalled `in` never samples after the
; device has moved on.
.side_set 1
.wrap_target
    out pins, 1     side 1       ; SCK high: MOSI changes, 1 tick before the fall
low:
    skip !rxfull    side 0       ; SCK falls: the device samples MOSI
    jmp low         side 0       ; RX FIFO full: keep SCK low (else cancelled)
    in pins, 1      side 1       ; SCK rises: sample MISO, steady since the last rise
.wrap
