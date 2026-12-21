.program last_standing
; Y = end marker. OSR holds this round, next visit in bits 2:0.
; ISR accumulates survivors for the next round, newest in bits 2:0.
; CRC is scratch (automatic updates off), all zeros or all ones.
    set y, 1
.wrap_target
    pull
    mov crc, null
    mov isr, y
    in osr, 12          ; prepend marker above the four raw counts
    mov osr, isr
    mov isr, y

; Each visit takes five ticks to prepare D. A zero retires immediately.
visit:
    out x, 3
    jmp x--, survive
    set x, 0 [1]
    jmp cell
survive:
    in x, 3             ; stack the decremented count
    mov crc, ~crc       ; toggle parity for every one
    mov x, y

; Tick numbers relative to the start of this cell, 10 ticks/us.
cell:
    mov pins, x [9]     ;  0  D
    set pins, 1 [14]    ; 10  C high
    mov x, osr          ; 25
    skip x!=y           ; 26  only at the marker, switch to the next round
    mov osr, isr        ; 27
    skip x!=y           ; 28
    mov isr, y          ; 29
    set pins, 0 [2]     ; 30  C low
    mov x, osr          ; 33
    jmp x!=y, visit     ; 34  another visit if any counts remain
    nop [4]             ; 35  otherwise match the five preparation ticks

    mov pins, crc [9]   ; parity cell
    set pins, 1 [19]
    set pins, 0 [9]
    mov pins, null      ; frame end
    set x, 19
idle:
    jmp x--, idle [19]  ; 20 * 20 ticks = 40 us before returning to pull
.wrap
