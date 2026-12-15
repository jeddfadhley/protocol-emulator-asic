; IEEE 1284 compatibility-mode forward transfer (host side), engine 0, CLKDIV 0 (1 tick = 20 ns).
; Pins: OUT_BASE 0, OUT_COUNT 8 -> D0..D7 on uio 0..7 (OUT_RIGHT: low byte of the FIFO word)
;       SET_BASE 8, SET_COUNT 1 -> nStrobe on uo_out[0]
;       IN_BASE 8               -> pin 0 of the wait = input pin 8 = ui_in[0] = Busy
; One host word = one byte (bits 7:0). Each phase below is 32 + 18 = 50 ticks = 1.0 us (>= 750 ns).
.program parallel_tx
.wrap_target
    pull block              ; next byte from the host (stalls while the FIFO is empty)
    wait 0 pin 0            ; Busy low (printer ready)
    out pins, 8      [31]   ; byte on D0-D7            \ data setup: 50 ticks
    nop              [17]   ;                          /
    set pins, 0      [31]   ; nStrobe low              \ strobe width: 50 ticks
    nop              [17]   ;                          /
    set pins, 1      [31]   ; nStrobe high             \ data hold: >= 50 ticks
    nop              [17]   ;                          / (+ pull + wait before D changes)
.wrap
