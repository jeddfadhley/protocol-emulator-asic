.program dsi_tx
; DSI (Digital Serial Interface, lighting) frame transmitter, as sigrok's
; "dsi" decoder reads it with polarity = active-low:
;   line idles high; Manchester, one half bit (Te) = 16 ticks;
;   start bit = the falling edge in the middle of it (first half high = idle,
;   second half low); then 8 data bits MSB first, bit b = ~b for one half
;   then b for one half (1 = low then high); then the line stays high (the
;   stop condition: two high halves) and an idle gap of 8 Te.
; Tick = Te / 16: CLKDIV = 2603 at 50 MHz (Te = 41664 clocks = 833.3 us).
; Config: out_base = set_base = pin, out_count = 1, set_count = 1,
; shift left (MSB first). Host: drive the pin high first; each TX word
; sends its high byte ([15:8]).
.wrap_target
    pull                        ; wait for a byte (line idle high)
    set y, 7                    ; 8 data bits
    set pins, 0      [14]       ; start bit, second half: low
bit:
    out x, 1                    ; 1 tick (15 + 1 = 16 for the half before)
    mov pins, ~x     [15]       ; first half: the inverted bit (16 ticks)
    mov pins, x      [13]       ; second half: the bit (14 + 1 + 1 = 16)
    jmp y--, bit
    nop                         ; keeps the last half 16 ticks
    set pins, 1      [15]       ; stop: line high
    set y, 7
gap:
    jmp y--, gap     [15]       ; 8 x 16 ticks of idle (plus the 17 above)
.wrap
