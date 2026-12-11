; DSI transmitter (Chronium, engine 0). Bus on pin 8 (uo_out[0]), idle high.
; CLKDIV 1301: one tick = 1302 clocks; one half-bit (Te) = 32 ticks = 41,664
; clocks = 833.28 us (spec 833.33 us, -0.006 %).
; The host pushes the level byte (0..255) as one 16-bit word. Bits 15..9 are
; discarded; bit 8 is always 0 and is sent as the start bit, then bits 7..0
; MSB first. Bi-phase (IEC 60929 Annex E): first half = ~bit, second = bit.
; OUT_BASE = SET_BASE = 8, OUT_COUNT = SET_COUNT = 1, MSB-first OSR.
.wrap_target
    set pins, 1     [31]  ; end of last cell -> idle high: 32 ticks
    set x, 3              ; 1
idle:
    jmp x--, idle   [31]  ; 4 x 32 = 128 ticks -> >= 161 ticks idle (5.03 Te)
    set y, 8              ; 9 cells: start bit + 8 level bits
pull_here:
    pull block           ; wait for the next level byte (idle stays high)
    out null, 7           ; drop bits 15..9; bit 8 (= 0) is the start bit
cell:
    out x, 1              ; 1 tick   (end of previous cell's second half)
    mov pins, ~x    [31]  ; first half: 32 ticks
    mov pins, x     [29]  ; second half: 30 + jmp 1 + out/nop 1 = 32 ticks
    jmp y--, cell         ; 1
    nop                   ; 1 (last cell's second half: 30 + 1 + 1 = 32)
.wrap
