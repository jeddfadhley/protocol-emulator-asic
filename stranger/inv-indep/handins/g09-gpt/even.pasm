.program even_halves
; One tick per 50 MHz clock. SET drives CLK, OUT and MOV drive DATA.
; CRC and CRC_X are ordinary scratch words (all CRC processing off).
.wrap_target
    pull
    mov isr, osr
    set y, 7
    mov y, ~y                ; -8
weight16:
    out x, 1
    mov y, y + x
    jmp !osre, weight16

    mov osr, isr
    mov crc, ~null           ; ~a, initially ~0
flip:
    out x, 1
    jmp !y, copy_a           ; balanced already: copy the whole suffix
    mov x, ~x
    in x, 1
    skip !xodd
    set x, 1
    skip xodd
    mov x, ~null             ; +1 for a new one, -1 for a new zero
    mov y, y + x
    mov x, crc
    jmp x--, save_a          ; decrement ~a
save_a:
    mov crc, x
    jmp next_a
copy_a:
    in x, 1 [10]
next_a:
    jmp !osre, flip

; ISR now holds H:L. Keep their sum, invariant under the exchanges.
    mov osr, isr
    mov isr, ~crc
    in null, 3
    mov crc, ~isr            ; ~(8*a + b), initially b = 0
    mov crc, crc swap
    out x, 8
    out y, 8
    mov isr, y
    in x, 8                  ; L:H
    mov y, y + x
    mov crc, y               ; park H+L in CRC_X
    mov crc, crc swap

    mov osr, x
    out null, 8
    set y, 3
    mov y, ~y                ; -4
weight8:
    out x, 1
    mov y, y + x
    jmp !osre, weight8

; Consume H from OSR. L is at the top of ISR, which also collects H'.
    mov osr, isr
    out null, 8
exchange:
    out x, 1
    jmp !y, copy_b
    skip !xodd
    jmp y--, add_low         ; subtract outgoing H bit
add_low:
    mov x, ::isr             ; incoming L bit at bit 0
    in x, 1
    skip !xodd
    set x, 1
    skip xodd
    set x, 0
    mov y, y + x             ; add incoming L bit
    mov x, crc
    jmp x--, save_b
save_b:
    mov crc, x
    jmp next_b
copy_b:
    in x, 1 [12]
next_b:
    jmp !osre, exchange

; Reconstruct L' = H + L - H'. Line up the seven header bits in OSR.
    mov osr, isr
    out null, 8
    out x, 8
    mov isr, ~crc
    in null, 9
    mov osr, isr
    mov crc, crc swap
    mov isr, x
    mov y, ~x
    mov y, y + crc
    set x, 1
    mov y, y + x
    in y, 8
    mov crc, isr             ; body H':L'

    set y, 6
pairs:
    out x, 1
    in x, 1
    mov x, ~x
    in x, 1
    jmp y--, pairs
    mov osr, isr
    out null, 2              ; 14 cells left in OSR
    set y, 29

; One cell lasts 200 clocks. Reload with the body at the header boundary.
cell:
    out pins, 1 [24]
    nop [24]
    set pins, 1 [24]
    nop [24]
    nop [24]
    nop [24]
    set pins, 0 [24]
    skip !osre
    mov osr, crc
    jmp y--, cell [22]
    mov pins, null [25]      ; clock 6000, return DATA low

; Idle for 2000 clocks including the next frame preparation (501 ticks).
; Here we spend 26 + 1 + 23 * 64 = 1499 ticks including the DATA clear.
    set x, 22
hold:
    nop [31]
    jmp x--, hold [31]
.wrap
