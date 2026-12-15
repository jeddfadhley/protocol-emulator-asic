.program timing
.trap expired
; Engine 0. CLKDIV 0, LINE = pin 0 relative to IN_BASE = 8.
; Complemented timestamps make elapsed-time comparisons wrap safe.
; X and Y initially hold offsets, CRC_X holds 170.
    mov osr, x                  ; -186
    mov isr, y                  ; -82
    wait 1 pin 0
idle:
    wait 0 pin 0
    mov x, ~time                ; F+1
    set flag, 6                 ; START in progress
    mov x, x + osr
    mov x, x + osr
    wait 1 pin 0 timeout
    set y, 29                   ; R+1
    mov x, x + time             ; R+2, X = START low - 372
    mov y, y + y
    jmp y--, test_start
test_start:
    skip x<y                    ; 0..56
    jmp bad
    mov x, ~time                ; R+7
    mov x, x + isr
    set flag, 5                 ; frame in progress
    clr flag, 6
    wait 0 pin 0 timeout
    mov crc, ~time              ; F+1, first digit
    mov x, x + time             ; F+2, X = START high - 88
    set y, 25
check_fall:
    skip x<y
    jmp bad
    mov x, crc
    mov crc, crc swap
    mov y, crc                  ; 170
    mov crc, crc swap
    wait 1 pin 0 timeout
    mov x, x + time             ; R+1, X = low - 1
    skip x<y
    jmp bad
    mput mac.rd, x              ; R+4, low-width table
    set flag, 4                 ; timeout now means possible GAP
    mov y, crc
    mget x, mac.rdq             ; R+7, zero invalid, bits 15 and 0 = digit
    jmp !x, bad
    skip !xodd
    set flag, 0
    skip !xneg
    set flag, 1
    set flag, 2                 ; digit ready
    mov x, y
    mov x, x + osr
    wait 0 pin 0 timeout        ; R+16 through R+592 inclusive
next_fall:
    mov crc, ~time              ; F+1, subsequent digit
    mov x, x + time             ; F+2, X = period - 186
    set y, 29
    clr flag, 4
    jmp check_fall
expired:
    skip flag 4                 ; R+593
    jmp bad
    set flag, 3                 ; tentative frame end
    clr flag, 4
    skip !txdata                ; R+597, reject early end of playback
    jmp bad
    jmp pin, idle               ; R+599 must still be high
bad:
    set flag, 7
halt:
    jmp halt
