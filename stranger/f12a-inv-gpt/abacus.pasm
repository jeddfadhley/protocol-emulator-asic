.program abacus
; One tick per sample. Both shifts go left, no autopush or autopull.
; Input/output bases 0, loopback on, SET and MOV each drive one bit.
.wrap_target
    pull block                  ; raw N, ahead of the channel words
    mov isr, osr                ; first check state = (N - 1) + 1
    mov x, osr
    jmp x--, ready              ; X = count digit
ready:
    wait 1 flag 0               ; all N words queued, clear ready flag

    set pins, 1        [24]     ; SYNC: (1 + 1 + 10) * 25 = 300
    set y, 9           [24]
sync:
    jmp y--, sync      [24]

    set pins, 0        [23]     ; count: 24 + (X + 1) * 25 + 1
count:
    jmp x--, count     [24]
    pull block                  ; first channel

digit:
    mov pins, ~pins    [11]     ; 19 fixed ticks through MOV ISR, Y
    out x, 2                    ; MSB pair, zero extended
    set y, 1
    mov y, y + x
    mov y, y + isr              ; Y = 1 + digit + s
    in null, 2                  ; ISR = 4s
    mov y, y + isr
    mov isr, y                  ; keep low 16 bits, only low 8 matter
hold:
    jmp x--, hold      [24]     ; (digit + 1) * 25 ticks

    ; All three paths to the next edge cost 6 ticks.
    skip !osre
    jmp slot_end
    jmp digit          [3]      ; another pair in this channel
slot_end:
    skip txdata
    jmp checksum
    pull block                  ; another channel
    jmp digit
checksum:
    mov osr, isr
    out null, 8                 ; discard upper byte

check_digit:
    mov pins, ~pins    [22]     ; 23 + 1 + (digit + 1) * 25 + 1
    out x, 2
check_hold:
    jmp x--, check_hold [24]
    jmp !osre, check_digit

    set pins, 1        [24]     ; CLOSE: (1 + 1 + 5) * 25 = 175
    set x, 4           [24]
close:
    jmp x--, close     [24]

    set pins, 0        [24]     ; GAP: (1 + 1 + 22) * 25 = 600
    set x, 21          [24]
gap:
    jmp x--, gap       [24]
    push block                  ; completion token, then idle at PULL
.wrap
