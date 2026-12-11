; EV1527 / PT2262-style code word transmitter on DOUT (pin 8 = uo_out[0]).
;
; Clock 50 MHz, CLKDIV = 1749: one tick = 1750 clocks = 35 us, so
; T = 350 us = 10 ticks exactly. A bit is 4T = 40 ticks:
;   1T high (set pins,1), 2T at the bit's level (out pins,1), 1T low.
;   bit 0 -> high 1T, low 3T;  bit 1 -> high 3T, low 1T.
; Sync: high 1T, then low 10 + 320 + 1 ticks (33.1T) before the next pull,
; plus 3 more ticks before the next word's first rising edge.
;
; Host gives three TX words per message (LSB first, OUT_RIGHT):
;   A = code[15:0], B = code[19:16], C = data[3:0].
; Config: SET_BASE = OUT_BASE = 8, SET_COUNT = OUT_COUNT = 1, OUT_RIGHT.

.wrap_target
    pull block              ; word A; line idles low while waiting
    set y, 15               ; 16 code bits C0..C15
    jmp bitA
tailA:
    set pins, 0      [9]    ; 1T low tail
bitA:
    set pins, 1      [9]    ; 1T high
    out pins, 1      [18]   ; 2T at bit level (19 ticks ...
    jmp y--, tailA          ; ... + 1 tick)
    set pins, 0      [6]    ; last bit of group: tail = 7 + 1 + 1 + 1 = 10
    pull block              ; word B (already in the FIFO)
    set y, 3                ; 4 code bits C16..C19
    jmp bitB
tailB:
    set pins, 0      [9]
bitB:
    set pins, 1      [9]
    out pins, 1      [18]
    jmp y--, tailB
    set pins, 0      [6]
    pull block              ; word C
    set y, 3                ; 4 data bits D0..D3
    jmp bitC
tailC:
    set pins, 0      [9]
bitC:
    set pins, 1      [9]
    out pins, 1      [18]
    jmp y--, tailC
    set pins, 0      [9]    ; tail of D3
    set pins, 1      [9]    ; sync: 1T high
    set pins, 0      [9]    ; sync low starts
    set x, 9
syncloop:
    jmp x--, syncloop [31]  ; 10 x 32 = 320 ticks
.wrap
