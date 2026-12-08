.program spi_master
; SPI master, mode 0 (CPOL = 0, CPHA = 0), MSB first. SCK period = 4 ticks
; (2 low, 2 high), at any CLKDIV including 0 (12.5 MHz at 50 MHz).
; Config: out_base = MOSI, in_base = MISO, side_base = SCK,
; autopull + autopush with both thresholds = bits per word, shift left.
; TX words are left-aligned (an 8-bit byte goes in bits [15:8]);
; RX words are right-aligned. Chip select is driven by the host.
;
; MISO is sampled on the falling edge that ends each bit, not on the rising
; edge. The device changes MISO only on falling edges, so the bit is still
; there, and the engine sees the pin 2 clocks late (the input
; synchronizer). That gives the device 4 * (CLKDIV + 1) - 2 clocks from
; the falling edge that asks for a bit to that bit reaching the chip's pin
; (2 clocks, 40 ns, at CLKDIV 0). The v4 version (2 instructions) sampled
; on the rising edge, which left 2 * CLKDIV clocks: none at CLKDIV 0,
; where it read every bit one bit late.
;
; A stalled `in` samples again when it completes, so it must never stall
; after SCK has fallen (the device has already moved on): while the RX
; FIFO is full the engine holds SCK high instead. Without autopush the
; FIFO never fills and this costs nothing. The trap-vector cache holds the
; word at high. Both the jump to high and its cancelled fallthrough take
; one tick. Between words the engine waits at `out` with SCK low after
; the last bit's sample.
.side_set 1
.trap high
.wrap_target
    out pins, 1     side 0       ; SCK low: MOSI changes, 1 tick before the rise
high:
    skip !rxfull    side 1       ; SCK rises: the device samples MOSI
    jmp high        side 1       ; RX FIFO full: keep SCK high (else cancelled)
    in pins, 1      side 0       ; SCK falls: sample MISO, steady since the last fall
.wrap
