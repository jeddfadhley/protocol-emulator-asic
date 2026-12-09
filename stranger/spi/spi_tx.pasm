.program spi_tx
; SPI controller, transmit side (mode 0: SCK idles low, MOSI changes while
; SCK is low, the device samples on the rising edge), MSB first.
; Pins: SCK = side_base, CS# = side_base + 1 (side-set bits 0 and 1),
; MOSI = out_base. Config: shift left (MSB first), autopull at 16.
; One transfer (CS# low throughout) per host command:
;   word 0: n - 1, n = number of bits (1..65536; 8 per byte)
;   then ceil(n / 16) data words, sent from bit 15 down; unused low bits of
;   the last word are discarded by the next pull.
; Each bit is 2 ticks: MOSI changes with SCK low, SCK high for one tick.
; If the host is slow, OUT stalls with SCK low and CS# still low.
.side_set 2
.wrap_target
    pull                side 2      ; idle: CS# high, SCK low
    out x, 16           side 2      ; x = n - 1; the next OUT autopulls data
bit:
    out pins, 1         side 0      ; CS# low, SCK low, MOSI = next bit
    jmp x--, bit        side 1      ; SCK rises: the device samples MOSI
    nop                 side 0      ; SCK low again before CS# rises
.wrap
