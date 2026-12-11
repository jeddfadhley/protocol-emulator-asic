; I2S (Philips) transmitter, clock master. Engine 0, CLKDIV 0 (50 MHz ticks).
; Pins: side-set bit 0 = SCK (pin 8), side-set bit 1 = WS (pin 9), OUT = SD (pin 10).
; One bit period = 16 clocks: 8 low (SD/WS change at the falling edge), 8 high.
; Data: autopull, threshold 16, MSB first; each 32-bit sample = 2 FIFO words
; (high half first). The TX FIFO is fed by DMA, so it only runs dry between
; messages; the engine then stalls on the MSB's `out` with SCK low.
.program i2s_tx
.side_set 2
    pull block      side 0b00       ; wait for the first message's data
    nop             side 0b00 [7]   ; lead period: WS low, SD don't-care
    nop             side 0b01 [7]   ; its rising edge
.wrap_target
    out pins, 1     side 0b00 [7]   ; left bit 31 (stall point between messages)
    set x, 29       side 0b01 [7]
lbits:
    out pins, 1     side 0b00 [7]   ; left bits 30..1
    jmp x--, lbits  side 0b01 [7]
    out pins, 1     side 0b10 [7]   ; left bit 0, WS already high (right)
    nop             side 0b11 [7]
    out pins, 1     side 0b10 [7]   ; right bit 31
    set x, 29       side 0b11 [7]
rbits:
    out pins, 1     side 0b10 [7]   ; right bits 30..1
    jmp x--, rbits  side 0b11 [7]
    out pins, 1     side 0b00 [7]   ; right bit 0, WS already low (next left)
    nop             side 0b01 [7]
.wrap
