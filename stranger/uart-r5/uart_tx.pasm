; UART 8N1 transmitter, LSB first, on pin 8 (uo_out[0]).
; CLKDIV = 61: one tick = 62 clocks; one bit = 7 ticks = 434 clocks
; (115207 bit/s at 50 MHz, +0.006 %).
; Host config: out_base = set_base = 8, set_count = 1, out_right, X = 7.
; Each TX FIFO word carries one byte in bits 7..0.
.wrap_target
    pull block              ; 1 tick (stalls, line at mark, until a byte comes)
    set pins, 0      [6]    ; start element: 7 ticks
bitloop:
    out pins, 1             ; data bit (LSB first): 1 tick ...
    jmp x--, bitloop [5]    ; ... + 6 = 7 ticks per data bit
    set pins, 1      [4]    ; stop element: 5 ticks here ...
    set x, 7                ; ... + 1 here + at least 1 for the next pull = 7
.wrap
