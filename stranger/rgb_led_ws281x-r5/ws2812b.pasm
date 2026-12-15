; WS2812B transmitter for Chronium, engine 0, CLKDIV 0 (1 tick = 1 clock = 20 ns).
; DIN = pin 8 (uo_out[0]): SET and OUT base 8, count 1. OUT shifts left (MSB first).
; TX FIFO (fed by DMA from the packet RAM), one word per item:
;   n-1, then for each pixel R, G, B (each 0..255 in the low byte).
; Every bit is 62 clocks: 20 high, 20 data level, 22 low.
;   0 code: high 20 (400 ns), low 42 (840 ns)
;   1 code: high 40 (800 ns), low 22 (440 ns)
; The firmware reorders to G, R, B on the wire. After the frame: >= 3078 clocks low (RESET).

.wrap_target
top:
    pull block                ; frame header: pixel count - 1 (pin idles low)
    mov y, osr
pixel:                        ; 5 clocks of overhead here sit in the previous bit's low time
    pull block                ; R
    mov isr, osr              ; keep R in ISR
    pull block                ; G
    out null, 8               ; drop the empty high byte
    set x, 6
g_loop:                       ; G7..G1
    set pins, 1     [19]
    out pins, 1     [19]
    set pins, 0     [20]
    jmp x--, g_loop
    set pins, 1     [19]      ; G0
    out pins, 1     [19]
    set pins, 0     [18]      ; 19 + 3 below = 22 low
    mov osr, isr              ; R
    out null, 8
    set x, 6
r_loop:                       ; R7..R1
    set pins, 1     [19]
    out pins, 1     [19]
    set pins, 0     [20]
    jmp x--, r_loop
    set pins, 1     [19]      ; R0
    out pins, 1     [19]
    set pins, 0     [18]      ; 19 + 3 below = 22 low
    pull block                ; B
    out null, 8
    set x, 6
b_loop:                       ; B7..B1
    set pins, 1     [19]
    out pins, 1     [19]
    set pins, 0     [20]
    jmp x--, b_loop
    set pins, 1     [19]      ; B0
    out pins, 1     [19]
    set pins, 0     [15]      ; 16 + jmp 1 + 5 at pixel: = 22 low
    jmp y--, pixel
    ; RESET: 3 x (1 + 32 x 32 + 1) = 3078 clocks low, then wait for the next frame
    set y, 2
rst_outer:
    set x, 31
rst_inner:
    jmp x--, rst_inner [31]
    jmp y--, rst_outer
.wrap
