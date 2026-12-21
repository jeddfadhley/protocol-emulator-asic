.program step
; Engine 1. X counts signed steps modulo 65536. The low two bits
; index the four jumps below. Y counts zeros still allowed, initially 3.
.define GO    0
.define ACK   1
.define FWD   2
.define RAW   3
.define HOME  4

    jmp phase0              ; also the entry point, X starts at 0
    jmp phase1
    jmp phase2
    jmp phase3

; A is bit 0, B is bit 1. SET PINS is clock 0 of each 50-clock step.
phase0:
    set pins, 3
    set flag, HOME
    jmp posted
phase1:
    set pins, 2
    clr flag, HOME
    jmp posted
phase2:
    set pins, 0
    clr flag, HOME
    jmp posted
phase3:
    set pins, 1
    clr flag, HOME
    jmp posted

posted:
    jmp !y, stuff           ; 3
    set flag, ACK           ; 4
    nop [31]                ; 5..36
    nop [1]                 ; 37..38
    wait 1 flag GO          ; 39, stalls between frames
    skip flag FWD           ; 40
    jmp reverse             ; 41
forward:
    set y, 3                ; 42
    mov x, ~x               ; X + 1 = ~(~X - 1)
    jmp x--, invert
invert:
    mov x, ~x
    jmp dispatch            ; 46
reverse:
    skip flag RAW           ; 42
    jmp y--, decrement      ; 43, skipped for closing turn
decrement:
    jmp x--, dispatch [2]   ; 44..46, decrements on either outcome
dispatch:
    mov osr, x              ; 47
    out pc, 2               ; 48, table jump at 49
stuff:
    nop [31]                ; 4..35, withhold ACK until after this F
    jmp forward [5]         ; 36..41
