.program spi_master_mode3
; SPI master, mode 3 (CPOL = 1, CPHA = 1), MSB first: spi_master_mode1 with
; SCK inverted. SCK idles high; on each falling edge both sides shift out a
; bit, on each rising edge the device samples MOSI. SCK period = 4 ticks
; (2 low, 2 high), at any CLKDIV including 0.
; Config: as spi_master_mode1 (autopush, NO autopull). Set the SCK pin high
; (PIN_SET) before enabling its output.
;
; MISO is sampled on the falling edge that starts the next bit (for the
; last bit of a word, 4 ticks after its falling edge, with SCK high): the
; device has 4 * (CLKDIV + 1) - 2 clocks to answer, as in spi_master. A
; full RX FIFO, or an empty TX FIFO, stalls the engine with SCK high.
.side_set 1
    jmp first       side 1       ; start: wait for the first word
more:
    in pins, 1      side 0       ; SCK falls: sample the bit before, which the device changes now
    out pins, 1     side 0       ; MOSI changes, 1 tick after the fall
.wrap_target
rise:
    jmp !osre, more side 1 [1]   ; SCK rises: the device samples MOSI; 2 ticks high
    in pins, 1      side 1       ; last bit of the word: sample MISO (autopush)
first:
    pull            side 1       ; next word, SCK high
    out pins, 1     side 0 [1]   ; first bit: SCK falls and MOSI changes; 2 ticks low
.wrap
