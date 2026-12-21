.program steps
; Output pins 2:0 = parked,B,A. Forward cycle (BA) 3 -> 2 -> 0 -> 1 -> 3.
; First four words are also the parked state's dispatch table.
    jmp idle
    jmp state1          ; 01 R
    jmp state2          ; 10 F
    jmp gap             ; 11 opening from idle only
gap:
    set x, 23
pause:
    nop                 [31]
    jmp x--, pause     [31]
    jmp state2
idle:
    set pins, 7         [31]
    nop                 [13]
    wait 1 flag 1
    mov osr, pins
    out pc, 2           ; dispatch JMP uses the 50th tick
state2:
    set pins, 2         [31]
    nop                 [14]
    wait 1 flag 1
    jmp pin, forward2
    jmp idle
forward2:
    jmp state0
state0:
    set pins, 0         [31]
    nop                 [14]
    wait 1 flag 1
    jmp pin, forward0
    jmp state2
forward0:
    jmp state1
state1:
    set pins, 1         [31]
    nop                 [14]
    wait 1 flag 1
    jmp pin, forward1
    jmp state0
forward1:
    jmp idle
