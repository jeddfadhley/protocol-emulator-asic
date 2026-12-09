; PWM transmitter: one period per pair of TX FIFO words.
; word 1: X = high ticks - 2, word 2: Y = low ticks - 6.
; High time = set(1) + hi loop (X+1)                      = X + 2 ticks
; Low time  = set(1) + lo loop (Y+1) + pull,mov,pull,mov  = Y + 6 ticks
; (no stalls as long as the TX FIFO is kept non-empty, e.g. by DMA)
.program pwm_tx
.wrap_target
    pull block
    mov x, osr
    pull block
    mov y, osr
    set pins, 1
hi: jmp x--, hi
    set pins, 0
lo: jmp y--, lo
.wrap
