.program spi_master_mode1
; SPI master, mode 1 (CPOL = 0, CPHA = 1), MSB first. SCK idles low; on each
; rising edge both sides shift out a bit, on each falling edge the device
; samples MOSI. SCK period = 4 ticks (2 high, 2 low), at any CLKDIV
; including 0; between words SCK stays low for 2 more ticks.
; Config: out_base = MOSI, in_base = MISO, side_base = SCK, autopush,
; NO autopull (the program pulls), push_thresh = pull_thresh = bits per
; word, shift left. TX words are left-aligned, RX words right-aligned.
; Chip select is driven by the host.
;
; MISO is sampled on the rising edge that starts the next bit (for the
; last bit of a word, 4 ticks after its rising edge, with SCK low). The
; device changes MISO only on rising edges, so it has 4 * (CLKDIV + 1) - 2
; clocks from the rising edge to the bit reaching the chip's pin, as in
; spi_master. Only the last bit's `in` can push, and it runs with SCK low,
; so a full RX FIFO stalls the engine with SCK low and MISO steady.
; While the TX FIFO is empty the engine waits at `pull` with SCK low.
.side_set 1
    jmp first       side 0       ; start: wait for the first word
more:
    in pins, 1      side 1       ; SCK rises: sample the bit before, which the device changes now
    out pins, 1     side 1       ; MOSI changes, 1 tick after the rise
.wrap_target
fall:
    jmp !osre, more side 0 [1]   ; SCK falls: the device samples MOSI; 2 ticks low
    in pins, 1      side 0       ; last bit of the word: sample MISO (autopush)
first:
    pull            side 0       ; next word, SCK low
    out pins, 1     side 1 [1]   ; first bit: SCK rises and MOSI changes; 2 ticks high
.wrap
