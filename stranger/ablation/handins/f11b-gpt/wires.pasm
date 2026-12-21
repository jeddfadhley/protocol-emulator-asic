.program wires
; Engine 1, four clocks per tick. U = 32 ticks. PINS = B:A.
; Flags 0..3 exchange bits with engine 0. Flag 4 selects a rising cell.
.wrap_target
    wait 1 flag 3
    set pins, 2 [31]
    set y, 1 [31]
a_low:
    jmp y--, a_low [31]
    set pins, 0 [31]
    set y, 1 [31]
both_low:
    jmp y--, both_low [31]
    set pins, 1 [31]
    set y, 1 [31]
b_low:
    jmp y--, b_low [31]

    set pins, 3 [31]        ; 144 ticks here + 48 to first lead
    set y, 2 [15]
announced:
    jmp y--, announced [31]

cell:
    set y, 2                ; 1 + 3*11 = 34 ticks
bit:
    skip flag 2             ; after EOF, no request and data stays zero
    set flag, 1 [3]
    set x, 0
    skip !flag 0
    set x, 1
    in x, 1
    clr flag, 0
    jmp y--, bit

    mov osr, isr            ; 14 ticks of preparation, OUT shifts right
    out y, 2                ; d = L-1
    out x, 1                ; w
    mov osr, ~isr
    out isr, 2              ; 3-d
    mov osr, null           ; state after lag
    skip !flag 4
    mov osr, ~null
    skip !flag 4            ; swap lead levels for rising cells
    mov x, ~x
    skip xodd
    set x, 2
    skip !xodd
    set x, 1

    mov pins, x [29]        ; lead to lag = 30 + 1 + 1 + 32*d
    jmp lag_test
lag_extra:
    nop [30]
lag_test:
    jmp y--, lag_extra

    mov pins, osr [7]       ; lag to next lead = 11 + 32*(3-d) + 5 + 48
    mov y, isr
    jmp rest_test
rest_extra:
    nop [30]
rest_test:
    jmp y--, rest_extra

    skip flag 4             ; five ticks on either continuing path
    jmp rising
    clr flag, 4
    skip flag 2
    jmp cell

    clr flag, 2             ; EOF after a rising cell, release bit engine
    push                    ; tell host this message has finished
    set y, 7
gap:
    jmp y--, gap [31]       ; at least 8*32*4 = 1024 clocks high
.wrap

rising:
    set flag, 4
    jmp cell [1]
