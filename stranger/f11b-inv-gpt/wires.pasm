; Engine 1, 10 clocks/tick. U = 10 ticks, each cell = 60 ticks.
; Pin values are written as BA. X holds the lead state, Y the lag state.
.program wires
.define FRAME 0
.define NEXT  1
.define BIT   2
.define DONE  3
.define FIN   4
.define LONG  5

.wrap_target
    wait 1 flag FRAME
    set pins, 2 [31]    ; A falls
    nop [7]
    set pins, 0 [31]    ; B falls
    nop [7]
    set pins, 1 [31]    ; A rises
    nop [7]
    set pins, 3 [31]    ; B rises, use this as tick 0 before cell 0
    set y, 0 [13]

prepare:
    ; Ticks from previous lead (or B rise). Build the next cell.
    clr flag, BIT        ; 46
    set flag, NEXT       ; 47  w
    set x, 2
    skip !flag BIT
    set x, 1
    clr flag, BIT        ; 51
    set flag, NEXT       ; 52  high bit of L-1
    skip x>=y           ; Y = 0 for falling, 0xffff for rising
    mov x, ~x           ; invert the lead state for rising cells
    clr flag, LONG
    skip !flag BIT
    set flag, LONG
    clr flag, BIT        ; 58
    set flag, NEXT       ; 59  low bit of L-1

    mov pins, x [6]     ;  0  lead
    skip !flag LONG     ;  7
    jmp late_lag
    skip flag BIT       ;  9
    mov pins, y [8]     ; 10  L = 1
    skip !flag BIT
    mov pins, y [20]    ; 20  L = 2
    jmp after_lag       ; 41
late_lag:
    nop [19]            ;  9
    skip flag BIT
    mov pins, y [8]     ; 30  L = 3
    skip !flag BIT
    mov pins, y [1]     ; 40  L = 4

after_lag:
    mov y, ~y           ; 42
    jmp !y, end_pair
    jmp prepare [1]     ; 44  always send a rising cell after falling
end_pair:
    skip flag DONE      ; 44  check for end only after a multiple of 6 bits
    jmp prepare
    set flag, FIN        ; 46  both wires high, release engine 0
    set y, 3
gap:
    jmp y--, gap [24]   ; 4 x 25 ticks = 1000 clocks minimum idle
.wrap
