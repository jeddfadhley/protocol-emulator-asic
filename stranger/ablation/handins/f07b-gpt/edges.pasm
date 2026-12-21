.program edges
; Engine 2. State suffix = last AB. JMP_PIN = A, IN_BASE = B.
; X holds complemented TIME at edge+17. Compare at edge+1, so X = d-17.
    pull
    mov isr, osr    ; 151-17
    pull            ; 500-17

ab00:
    wake pin
    wait 1 pin 0
    mov x, x + time
    skip !flag 3
    jmp bypass00        ; long idle or already bad
    set y, 13
    skip x>=y
    set flag, 3          ; too close
    mov y, isr
    skip x<y
    jmp gap00
    jmp sample00 [2]
gap00:
    mov y, osr
    skip x>=y
    set flag, 2          ; short inter-frame silence
sample00:
    mov x, pins
    jmp pin, a00

b00:
    skip xodd
    set flag, 3          ; B not at expected level
    mov x, ~time
    set flag, 1
    ljmp ab01

a00:
    skip !xodd
    set flag, 3          ; B not at expected level
    mov x, ~time
    set flag, 0
    ljmp ab10

bypass00:
    jmp sample00 [8]
ab01:
    wake pin
    wait 0 pin 0
    mov x, x + time
    skip !flag 3
    jmp bypass01        ; long idle or already bad
    set y, 13
    skip x>=y
    set flag, 3          ; too close
    mov y, isr
    skip x<y
    jmp gap01
    jmp sample01 [2]
gap01:
    mov y, osr
    skip x>=y
    set flag, 2          ; short inter-frame silence
sample01:
    mov x, pins
    jmp pin, a01

b01:
    skip !xodd
    set flag, 3          ; B not at expected level
    mov x, ~time
    set flag, 1
    ljmp ab00

a01:
    skip xodd
    set flag, 3          ; B not at expected level
    mov x, ~time
    set flag, 0
    ljmp ab11

bypass01:
    jmp sample01 [8]
; Page alignment
    nop
; Page 1
ab10:
    wake !pin
    wait 1 pin 0
    mov x, x + time
    skip !flag 3
    jmp bypass10        ; long idle or already bad
    set y, 13
    skip x>=y
    set flag, 3          ; too close
    mov y, isr
    skip x<y
    jmp gap10
    jmp sample10 [2]
gap10:
    mov y, osr
    skip x>=y
    set flag, 2          ; short inter-frame silence
sample10:
    mov x, pins
    jmp pin, b10

a10:
    skip !xodd
    set flag, 3          ; B not at expected level
    mov x, ~time
    set flag, 0
    ljmp ab00

b10:
    skip xodd
    set flag, 3          ; B not at expected level
    mov x, ~time
    set flag, 1
    ljmp ab11

bypass10:
    jmp sample10 [8]
ab11:
    wake !pin
    wait 0 pin 0
    mov x, x + time
    skip !flag 3
    jmp bypass11        ; long idle or already bad
    set y, 13
    skip x>=y
    set flag, 3          ; too close
    mov y, isr
    skip x<y
    jmp gap11
    jmp sample11 [2]
gap11:
    mov y, osr
    skip x>=y
    set flag, 2          ; short inter-frame silence
sample11:
    mov x, pins
    jmp pin, b11

a11:
    skip xodd
    set flag, 3          ; B not at expected level
    mov x, ~time
    set flag, 0
    ljmp ab01

b11:
    skip !xodd
    set flag, 3          ; B not at expected level
    mov x, ~time
    set flag, 1
    ljmp ab10

bypass11:
    jmp sample11 [8]
