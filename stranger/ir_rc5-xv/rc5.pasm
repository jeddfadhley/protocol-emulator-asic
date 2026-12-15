.program rc5
; Each tick is 40 us. Rearm 31 ticks after every midpoint, past
; the optional boundary but before even two closely spaced rises.
.wrap_target
    wait 0 edge 0       [30]    ; falling midpoint of S1
    wait any edge 0             ; S2
    mov y, pins                 ; pin = ~S2 = C6, save until after A0
    set x, 5            [1]     ; 4 ticks including S2 wait completion

address:
    nop                 [26]    ; 27 more ticks before rearming
    wait any edge 0             ; T, A4 ... A0
    mov osr, ~pins              ; low after the midpoint means one
    in osr, 1
    jmp x--, address            ; 4 ticks from midpoint through jump

    in y, 1                     ; insert C6 next to C5 ... C0
    set x, 5            [25]    ; 4 + 1 + 26 ticks from A0 to C5 wait
command:
    wait any edge 0
    mov osr, ~pins
    in osr, 1                   ; autopush at 13 bits: T AAAAA CCCCCCC
    jmp x--, command    [27]    ; 31 ticks, then wrap after C0
.wrap
