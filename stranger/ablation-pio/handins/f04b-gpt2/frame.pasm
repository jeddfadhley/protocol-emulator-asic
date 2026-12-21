.program frame
.side_set 1
; Byte mailbox on pins 7..14, check marker on 15. Flag 0 = full.
; The first OUT auto-pulls the address. Each add path leaves OSR empty
; at threshold 8, including when the header is the only input byte.
start:
    out isr, 8         side 0
    pull               side 0
    in osr, 4          side 0     ; H = address << 4 | length
    mov y, osr         side 0     ; remaining data bytes
    mov osr, isr       side 0
    set x, 0           side 0
.wrap_target
    mov pins, osr      side 0
    set flag, 0        side 0
    mov isr, y         side 0
    jmp pin, negative  side 0     ; byte b >= 128

    mov x, ~x          side 0     ; ~(~x - b) = x + b
    out y, 8           side 0
    jmp test           side 0
negative:
    mov osr, ~osr      side 0     ; subtract (255 - b) + 1 instead
    out y, 8           side 0
subtract:
    jmp x--, test      side 0     ; decrement even when crossing zero
test:
    jmp y--, subtract  side 0
    jmp pin, ready     side 0
    mov x, ~x          side 0
ready:
    wait 0 flag 0      side 0 [2] ; keep byte stable through reader's MOV
    mov y, isr         side 0
    jmp y--, more      side 0
    mov pins, x        side 1     ; final low byte
    set flag, 0        side 1
    wait 0 flag 0      side 1 [2]
    jmp start          side 0

more:
    mov isr, x         side 0
    in x, 8            side 0     ; duplicate low byte
    mov osr, isr       side 0
    out null, 7        side 0
    out x, 8           side 0     ; bits 14..7 = rol8(check, 1)
    pull               side 0
.wrap
