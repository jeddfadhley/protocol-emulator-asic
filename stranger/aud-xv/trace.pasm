.program aud
; IN_BASE = 8 (AUDATA0), edge 7 = AUDCK, JMP_PIN = AUDSYNC#.
; Both shifters go right. X = destination[15:0], CRC = [31:16].
; Y = 4 at command boundaries, saving a tick for the shortest branch.
; Each branch pushes B, low half, high half. DMA drains all three.

.wrap_target
command:
    wait 1 edge 7
    mov osr, pins
    jmp pin, decode
idle:                       ; PC 3, also reached by an idle nibble
    jmp command
decode:
    out pc, 4               ; dispatch only on AUDATA[3:0]
save_high:
    mov crc, isr
    push
    jmp command

; Keep these entry points at PCs 8 through 11.
cmd4:
    jmp four
cmd8:
    jmp eight
cmd16:
    jmp sixteen
cmd32:
    set y, 16
    mov y, y + y
    mov isr, y
    push

    wait 1 edge 7
    in pins, 4
    set y, 2
low_tail:
    wait 1 edge 7
    in pins, 4
    jmp y--, low_tail
    mov x, isr
    push

    set y, 3
high:
    wait 1 edge 7
    in pins, 4
    jmp y--, high
    set y, 4
    jmp save_high

sixteen:
    set y, 16
    mov isr, y
    push
    wait 1 edge 7
    in pins, 4
    set x, 2                ; all of X will be replaced, so use it to count
    set y, 4
half_tail:
    wait 1 edge 7
    in pins, 4
    jmp x--, half_tail
    jmp finish

eight:
    set y, 8
    mov isr, y
    push
    wait 1 edge 7
    in pins, 4
    set y, 4
    mov osr, x
    out null, 8
    wait 1 edge 7
    in pins, 4
    in osr, 8               ; complete the word with X[15:8]
    jmp finish

four:
    mov isr, y
    push
    mov osr, x
    wait 1 edge 7
    in pins, 4
    out null, 4
    in osr, 12              ; complete the word with X[15:4]
finish:
    mov x, isr
    push
    mov isr, crc
    push
.wrap
