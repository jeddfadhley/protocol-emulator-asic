.program ordinal
; Engine 0, two clocks per tick. TX starts with len(data), then pairs
; of bytes (tag first, high byte of each word first).
; CRC holds the remaining length, swapped out for the spare byte in flight.
; ISR holds the 1-based weight. ACC holds 7 plus the weighted sum.
.wrap_target
    pull
    mov crc, osr
    set x, 1
    mov isr, x
    in null, 8
    mput mac.cfg, isr   ; UA = 1 for S up to 34687. Keep B signed for -251.
    mov isr, x
    set y, 7
    mput mac.mula, x
    mput mac.mul, y

    ; SOF 3210
    set pins, 7 [19]
    set pins, 3 [19]
    set pins, 1 [19]
    set pins, 0 [31]
    jmp payload [1]

after_low:
    mov x, crc
    skip !flag 0
    jmp eof
    jmp x--, more

    ; Convert S = ACC0 to S mod 251. 261*251 = 65536 - 25, so
    ; floor(261*S/65536) is the quotient or one below it.
    mget x, mac.acc0
    mput mac.mula, x
    set y, 16
    mov isr, y
    set y, 5
    in y, 4
    mput mac.mul, isr [1]
    mget isr, mac.acc1
    mput mac.mula, isr
    mov isr, ~null
    in y, 8             ; ISR = 0xff05 = -251
    mput mac.mul, isr [1]
    mget y, mac.acc0
    mov x, x + y
    mov osr, x
    mov x, x + isr
    skip xneg
    mov osr, x
    set flag, 0         ; the byte about to be sent is the check
    jmp high [2]

more:
    mov crc, x [14]
payload:
    mov x, isr
    skip !xodd          ; even weights use the second byte of the pair
    pull
    out x, 8
    mov crc, crc swap
    mov crc, osr
    mput mac.mula, isr
    mput mac.macc, x
    mov osr, x
high:
    out null, 8
    out x, 4
    mov y, x
    mov x, x + x
    mov x, x + y
    page 1
    mov pc, x

eof:
    nop [31]
    ; EOF 3012
    set pins, 8 [19]
    set pins, 9 [19]
    set pins, 11 [19]
    set pins, 15
    clr flag, 0
    set y, 28 [12]
silence:
    jmp y--, silence [24]
.wrap

; Pages 1 and 2. Jump to word 3*V of the page. The first two
; edges occupy 20 and 19 ticks, then a 1-tick jump selects the
; third level. The last edge of each group is common to the page.

; Page 1 raises the wires for the high nibble.
high_table:
    set pins,  1 [19]     ;  0  0123
    set pins,  3 [18]
    jmp up_last3
    set pins,  1 [19]     ;  1  0132
    set pins,  3 [18]
    jmp up_last2
    set pins,  1 [19]     ;  2  0213
    set pins,  5 [18]
    jmp up_last3
    set pins,  1 [19]     ;  3  0231
    set pins,  5 [18]
    jmp up_last1
    set pins,  1 [19]     ;  4  0312
    set pins,  9 [18]
    jmp up_last2
    set pins,  1 [19]     ;  5  0321
    set pins,  9 [18]
    jmp up_last1
    set pins,  2 [19]     ;  6  1023
    set pins,  3 [18]
    jmp up_last3
    set pins,  2 [19]     ;  7  1032
    set pins,  3 [18]
    jmp up_last2
    set pins,  2 [19]     ;  8  1203
    set pins,  6 [18]
    jmp up_last3
    set pins,  2 [19]     ;  9  1230
    set pins,  6 [18]
    jmp up_last0
    set pins,  2 [19]     ; 10  1302
    set pins, 10 [18]
    jmp up_last2
    set pins,  2 [19]     ; 11  1320
    set pins, 10 [18]
    jmp up_last0
    set pins,  4 [19]     ; 12  2013
    set pins,  5 [18]
    jmp up_last3
    set pins,  4 [19]     ; 13  2031
    set pins,  5 [18]
    jmp up_last1
    set pins,  4 [19]     ; 14  2103
    set pins,  6 [18]
    jmp up_last3
    set pins,  4 [19]     ; 15  2130
    set pins,  6 [18]
    jmp up_last0

up_last0:
    set pins, 14 [18]
    jmp up_end
up_last1:
    set pins, 13 [18]
    jmp up_end
up_last2:
    set pins, 11 [18]
    jmp up_end
up_last3:
    set pins,  7 [18]
    jmp up_end
up_end:
    set pins, 15 [21]
    nop [21]
    out x, 4
    mov y, x
    mov x, x + x
    mov x, x + y
    page 2
    mov pc, x

; Page 2 lowers the wires for the low nibble.
low_table:
    set pins, 14 [19]     ;  0  0123
    set pins, 12 [18]
    jmp down_last3
    set pins, 14 [19]     ;  1  0132
    set pins, 12 [18]
    jmp down_last2
    set pins, 14 [19]     ;  2  0213
    set pins, 10 [18]
    jmp down_last3
    set pins, 14 [19]     ;  3  0231
    set pins, 10 [18]
    jmp down_last1
    set pins, 14 [19]     ;  4  0312
    set pins,  6 [18]
    jmp down_last2
    set pins, 14 [19]     ;  5  0321
    set pins,  6 [18]
    jmp down_last1
    set pins, 13 [19]     ;  6  1023
    set pins, 12 [18]
    jmp down_last3
    set pins, 13 [19]     ;  7  1032
    set pins, 12 [18]
    jmp down_last2
    set pins, 13 [19]     ;  8  1203
    set pins,  9 [18]
    jmp down_last3
    set pins, 13 [19]     ;  9  1230
    set pins,  9 [18]
    jmp down_last0
    set pins, 13 [19]     ; 10  1302
    set pins,  5 [18]
    jmp down_last2
    set pins, 13 [19]     ; 11  1320
    set pins,  5 [18]
    jmp down_last0
    set pins, 11 [19]     ; 12  2013
    set pins, 10 [18]
    jmp down_last3
    set pins, 11 [19]     ; 13  2031
    set pins, 10 [18]
    jmp down_last1
    set pins, 11 [19]     ; 14  2103
    set pins,  9 [18]
    jmp down_last3
    set pins, 11 [19]     ; 15  2130
    set pins,  9 [18]
    jmp down_last0

down_last0:
    set pins,  1 [18]
    jmp down_end
down_last1:
    set pins,  2 [18]
    jmp down_end
down_last2:
    set pins,  4 [18]
    jmp down_end
down_last3:
    set pins,  8 [18]
    jmp down_end
down_end:
    set pins, 0 [7]
    mov osr, crc        ; restore the spare byte, length and next weight
    mov crc, crc swap
    set x, 1
    mov x, x + isr
    mov isr, x
    ljmp after_low
