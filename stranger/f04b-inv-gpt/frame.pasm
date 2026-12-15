.program frame
; Engine 0: TX words are address, length, then individual data bytes.
; One tick per clock. Times below are offsets from the latest STEP.
.define FORWARD 0
.define STEP 1
.define IDLE 2
.define CHECK 3

.wrap_target
    pull
    set x, 24
gap:
    nop [31]
    jmp x--, gap [31]       ; 25 * 64 clocks after the address arrives

    mov isr, osr
    pull
    in osr, 4               ; H = (address << 4) | length
    mov crc, osr
    mov crc, crc swap       ; save remaining count in the other half
    mov crc, isr            ; first check value is H
    mov osr, isr
    clr flag, CHECK
    set y, 2                ; countdown for third zero, spans all bytes

    set flag, FORWARD
    set x, 2
opening:
    set flag, STEP [24]
    jmp x--, opening [24]
    set flag, STEP [31]     ; fourth F
    jmp bit [13]

bit:                        ; t=46
    out x, 1
    clr flag, FORWARD
    skip !xodd
    set flag, FORWARD
    set flag, STEP [19]     ; t=0
    jmp !x, zero            ; t=20
    set y, 2
    jmp advance
zero:
    jmp y--, advance [1]    ; t=21, fall through on third zero
    set flag, FORWARD [26]
    set flag, STEP [19]     ; stuffed F, even after the last bit of C
    set y, 2 [2]

advance:                    ; t=23
    skip !osre
    jmp boundary
    jmp bit [20]

boundary:                   ; t=25
    skip !flag CHECK
    jmp closing
    mov crc, crc swap
    mov x, crc
    jmp !x, send_check
    jmp x--, more
more:                       ; t=31
    mov crc, x
    mov crc, crc swap
    mov osr, crc
    out null, 7
    mov isr, crc
    in osr, 1               ; low byte now holds rol8(c, 1)
    mov x, isr
    pull                    ; DMA has the next data byte ready
    mov x, x + osr
    mov crc, x              ; only bits 7:0 matter, even on carry
    jmp bit [4]             ; t=41

send_check:                 ; t=30
    mov crc, crc swap
    mov osr, crc
    set flag, CHECK
    jmp bit [12]

closing:                    ; t=27
    clr flag, FORWARD
    set x, 2 [21]
reverse:
    set flag, STEP [24]
    jmp x--, reverse [24]
last_or_park:
    set flag, STEP [24]     ; fourth R, then F until phase zero
    set flag, FORWARD       ; t=25, direction already consumed
    skip flag IDLE
    jmp last_or_park [22]
    push                    ; one completion token per message
.wrap
