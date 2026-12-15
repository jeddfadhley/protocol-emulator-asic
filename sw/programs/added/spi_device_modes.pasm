.program spi_device_modes
; SPI device (peripheral) in any of the four modes, MSB first, 8-bit words.
; Each byte from MOSI is pushed to the RX FIFO. Each byte sent on MISO
; comes from the TX FIFO (the byte in bits 15-8), or is X when the FIFO is
; empty (set X = 0xFF00 to answer 0xFF). MISO floats while deselected.
;
; Every clock wait is `wait any edge`, so the clock's idle level (CPOL)
; needs no setting. Y selects the phase: Y = 0 for CPHA 0 (modes 0 and 2:
; the first bit goes out when selected, MOSI is sampled on the first edge
; of each bit), Y = 1 for CPHA 1 (modes 1 and 3: each bit goes out on the
; first edge, MOSI is sampled on the second). `wake pin` (JMP_PIN = CS_N)
; ends every clock wait when the controller deselects, so a transfer cut
; short mid-byte is dropped and the next one starts aligned.
;
; Pins: MOSI = in_base, SCK = in_base + 1, CS_N = in_base + 2 = jmp_pin,
; MISO = out_base = set_base.
; Config: CLKDIV = 0, set_count = 1, out_count = 1, autopush at 8,
; pull_thresh = 8, Y = CPHA, X = reply when the TX FIFO is empty.
; SCK up to clk / 16: each edge must come at least 8 clocks after the one
; before (7 fails in the tests), and MISO changes 6 clocks after the edge
; that shifts it (the controller samples half a period later). A reply byte
; is taken from the TX FIFO when its first bit is due. With CPHA 0 that is
; the last edge of the byte before, so the byte due after a frame's last
; byte is taken and then dropped when the next frame starts, as in
; spi_device. With CPHA 1 no reply byte is lost between frames.
.wrap_target
idle:
    wait 0 pin 2                ; selected
    set pindirs, 1              ; drive MISO
    pull noblock                ; the first reply byte, or X
    jmp !y, first               ; CPHA 0: the first bit goes out now
    jmp shift                   ; CPHA 1: it goes out on the first edge
first:
    out pins, 1
sample:
    wake pin                    ; CS_N rising also ends the next wait
    wait any edge 1             ; the edge that samples
    jmp pin, deselected
    in pins, 1                  ; MOSI (autopush every 8 bits)
shift:
    wake pin
    wait any edge 1             ; the edge that shifts
    jmp pin, deselected
    skip !osre                  ; reply byte used up:
    pull noblock                ;   the next one, or X
    out pins, 1                 ; the next MISO bit
    jmp sample
deselected:
    set pindirs, 0              ; release MISO
    mov isr, null               ; drop a partial byte
.wrap
