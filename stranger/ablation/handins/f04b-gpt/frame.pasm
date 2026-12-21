.program frame
; Engine 0. Request a step with GO and hold FWD and RAW stable until ACK.
.define GO     0
.define ACK    1
.define FWD    2
.define RAW    3
.define HOME   4
; These two flags are private to engine 0.
.define UPPER  5
.define CHECK  6

    wait 1 flag ACK         ; initial idle write by engine 1
start:
    pull                    ; address
    mov x, osr
    pull                    ; length
    mov y, osr
    in y, 4                 ; IN shifts right. Build H in the low byte.
    in x, 4
    in null, 8
    mov osr, isr            ; H is also the first running check

    set x, 24
gap:
    nop [31]
    jmp x--, gap [31]       ; 25 * 64 clocks with both wires high

    clr flag, UPPER
    clr flag, CHECK
    clr flag, RAW
    set flag, FWD
    set x, 3
opening:
    set flag, GO
    wait 1 flag ACK
    jmp x--, opening

bit:
    out x, 1
    clr flag, FWD
    skip !xodd
    set flag, FWD
    set flag, GO
    wait 1 flag ACK         ; includes any stuffed step
    jmp !osre, bit          ; PULL_THRESH = 8, autopull off

    skip !flag CHECK
    jmp closing
    jmp y--, data
    mov osr, isr            ; send low byte of final check
    set flag, CHECK
    jmp bit

data:
    skip !flag UPPER
    jmp upper_byte
    pull                    ; two payload bytes, first in low half
    set flag, UPPER
    jmp update
upper_byte:
    mov osr, osr            ; second byte now low. Restart the bit count.
    clr flag, UPPER
update:
    mov x, isr
    in x, 8
    in x, 8                 ; ISR = c:c
    in null, 7              ; low byte = rol8(c, 1)
    mov x, isr
    mov x, x + osr          ; only the low byte matters
    mov isr, x
    jmp bit

closing:
    set flag, RAW           ; suppress stuffing during the four R steps
    clr flag, FWD
    set x, 3
reverse:
    set flag, GO
    wait 1 flag ACK
    jmp x--, reverse
    set flag, FWD
park:
    skip !flag HOME
    jmp start
    set flag, GO
    wait 1 flag ACK
    jmp park
