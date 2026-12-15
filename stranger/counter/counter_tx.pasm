.program counter_tx
; Edge-counter stimulus: each TX FIFO word N (1..65535) makes N edges on the
; DATA pin (toggling, 4 ticks apart), then a low pulse on the RESET pin
; (side-set) whose falling edge clears the decoder's counters.
; Config: out_base = DATA, out_count = 1, side_base = RESET.
; The host sends N - 1 (the loop runs X + 1 times). Y holds the DATA level.
.side_set 1
.wrap_target
    pull                side 1      ; RESET idles high while waiting
    out x, 16           side 1
toggle:
    mov y, ~y           side 1
    mov pins, y         side 1 [1]  ; one edge on DATA
    jmp x--, toggle     side 1
    nop                 side 1 [3]  ; settle before the reset
    nop                 side 0 [3]  ; RESET low (falling edge = reset)
.wrap
