.program check
; Engine 1. ISR holds the remainder left justified between digits.
; Shift in the implicit four zero bits at the start of T.
init:
    set x, 4
    mov isr, x
    set x, 11
    in x, 4
    in null, 8          ; FF advanced by four zeros = 4B
ready:
    wake flag 7
    wait 1 flag 6
    skip !flag 7
    jmp finish
    mov osr, isr
    page 1
    out pc, 2           ; top two remainder bits

finish:
    mov x, isr
    clr flag, 4
    jmp !x, good
    jmp ack
good:
    set flag, 4
ack:
    clr flag, 7
    jmp init

; Six old bits remain in OSR. Copy runs, complementing only
; those under set mask bits, then append the two low bits.

fb0:  ; XOR 00
    out isr, 6
    in null, 10
    jmp ready
fb1:  ; XOR 1D
    out isr, 3
    out x, 3
    mov x, ~x
    in x, 3
    set x, 1
    in x, 2
    in null, 8
    jmp ready
fb2:  ; XOR 3A
    out isr, 2
    out x, 3
    mov x, ~x
    in x, 3
    out x, 1
    in x, 1
    set x, 2
    in x, 2
    in null, 8
    jmp ready
fb3:  ; XOR 27
    out isr, 2
    out x, 1
    mov x, ~x
    in x, 1
    out x, 2
    in x, 2
    out x, 1
    mov x, ~x
    in x, 1
    set x, 3
    in x, 2
    in null, 8
    jmp ready
; Page alignment
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; Page 1
    jmp high0
    jmp high1
    jmp high2
    jmp high3
high0:
    skip !flag 4
    jmp upper0
    skip !flag 5
    jmp low0
    ljmp fb0
low0:
    ljmp fb1
upper0:
    skip !flag 5
    jmp both0
    ljmp fb2
both0:
    ljmp fb3

high1:
    skip !flag 4
    jmp upper1
    skip !flag 5
    jmp low1
    ljmp fb1
low1:
    ljmp fb0
upper1:
    skip !flag 5
    jmp both1
    ljmp fb3
both1:
    ljmp fb2

high2:
    skip !flag 4
    jmp upper2
    skip !flag 5
    jmp low2
    ljmp fb2
low2:
    ljmp fb3
upper2:
    skip !flag 5
    jmp both2
    ljmp fb0
both2:
    ljmp fb1

high3:
    skip !flag 4
    jmp upper3
    skip !flag 5
    jmp low3
    ljmp fb3
low3:
    ljmp fb2
upper3:
    skip !flag 5
    jmp both3
    ljmp fb1
both3:
    ljmp fb0

