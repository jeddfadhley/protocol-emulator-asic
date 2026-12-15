.program data
; NRZ RX_BIT on pin 12 is SDA from one clock ago. Pack pairs of
; MSB-first bytes into the DMA ring, high byte first.
.wrap_target
    wait 1 gpio 9
    in pins, 1
    wait 0 gpio 9
.wrap
