.program edges_tx
; Edge-interval generator for sigrok's "timing" decoder.
; Each TX FIFO word I (16 bits) is the time, in ticks, from the previous
; edge to the next one. The line toggles once per word: high, low, high...
; Every path from one edge to the next costs 5 ticks of overhead plus a
; countdown of I - 5, so edges land exactly I ticks apart (I >= 5).
; Config: set_base = the output pin, set_count = 1, Y = -5 (0xFFFB).
; Feed: TX DMA from the packet RAM (the loop eats one word per >= 5 ticks).
.wrap_target
    pull                    ; 1  next interval I
    mov x, osr              ; 2
    mov x, x + y            ; 3  X = I - 5
up:
    jmp x--, up             ;    I - 4 ticks
    set pins, 1             ; 5  rising edge
    pull                    ; 1
    mov x, osr              ; 2
    mov x, x + y            ; 3
down:
    jmp x--, down           ;    I - 4 ticks
    set pins, 0             ; 5  falling edge
.wrap
