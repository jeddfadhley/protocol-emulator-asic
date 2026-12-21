.program bytes
.side_set 1
; OSR shifts right. Host word 0 is addr in the low byte, size in the high.
; Bus 7..14 carries one byte. Side pin 15 tags the check byte.
start:
    pull                side 0
    out isr, 8          side 0
    mov y, osr          side 0
    in y, 4             side 0   ; H, also the first check value
    mov x, isr          side 0
    mov pins, x         side 0
.wrap_target
publish:
    set flag, 0         side 0
    wait 0 flag 0       side 0 [3]  ; hold through reader's MOV
    jmp y--, data       side 0
    mov pins, x         side 1
    set flag, 0         side 1
    wait 0 flag 0       side 1 [3]
    jmp start           side 1
data:
    ; Only X[7:0] matters. Append bits 6..0,7 to rotate one place.
    mov osr, x          side 0
    out null, 7         side 0
    in x, 7             side 0
    in osr, 1           side 0
    mov x, isr          side 0
    mov isr, y          side 0   ; save remaining count
    pull                side 0
    mov pins, osr       side 0
    jmp pin, negative   side 0   ; bus bit 7
    ; 0..127: subtract byte from ~X, then invert again.
    mov x, ~x           side 0
    mov y, osr          side 0
    jmp test            side 0
negative:
    ; 128..255: subtract (255-byte)+1 from X.
    mov osr, ~osr       side 0
    out y, 8            side 0
subtract:
    jmp x--, test       side 0   ; both paths decrement, including from 0
test:
    jmp y--, subtract   side 0
    jmp pin, restore    side 0
    mov x, ~x           side 0
restore:
    mov y, isr          side 0
.wrap
