.program st7735_tx
; ST7735 4-wire serial write (controller side): SPI mode 0, MSB first,
; with a D/C line. One TX FIFO word per byte:
;     bit 15     = D/C (0 = command, 1 = data/parameter)
;     bits 14:7  = the byte, MSB first
; Pins: side_base = CS# (side bit 0) and CLK (side bit 1, pin CS#+1);
;       out_base = MOSI, and D/C = MOSI + 1 (out_count 2).
; The first `out pins, 2` writes D/C and the byte's MSB together (shift
; left: OSR bit 15 -> value bit 1 -> pin out_base+1 = D/C, bit 14 -> MOSI).
; CS# goes low for each byte and high between bytes. MOSI and D/C change
; only while CLK is low; the display samples on the rising edge.
; Config: shift left, no autopull. CLK period = 2 ticks.
.side_set 2                     ; side value: bit 0 = CS#, bit 1 = CLK
.wrap_target
    pull            side 1      ; idle: CS# high, CLK low; wait for a byte
    out pins, 2     side 0      ; CS# low: D/C and bit 7 set up
    set x, 6        side 2      ; CLK rises: bit 7 sampled
bit:
    out pins, 1     side 0      ; CLK falls, next bit set up
    jmp x--, bit    side 2      ; CLK rises: bit sampled
    nop             side 0      ; CLK falls after bit 0, CS# still low
.wrap
