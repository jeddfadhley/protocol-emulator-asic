; Engine 1. For the first 100 ticks after either edge, watch every
; sample for a reversal, including the very next sample. By the time
; this guard times out, engine 0 is already waiting for the next edge.
.program pack
.trap guarded
fall:
    set x, 0
    wake flag 1
    wait 0 pin 0
    wait 1 pin 0 timeout
    skip !flag 1
    jmp begin
bad:
    set flag, 0
stop:
    jmp stop
rise:
    set x, 1
    wait 1 pin 0
    wait 0 pin 0 timeout
    jmp bad
guarded:
    jmp !x, rise
    jmp fall

; Replace the spacing list in place. CRC = read pointer, CRC_X =
; elapsed from frame start, OSR = current cell number.
begin:
    mov crc, y                  ; 129, first spacing
    mput mac.pw, y
frame:
    mov osr, null
    mov crc, crc swap
    mov crc, null
    mov crc, crc swap
interval:
    mov y, crc
    mput mac.rd, y
    set x, 1
    mov x, x + y
    mov crc, x
    mget x, mac.rdq
    skip !xneg
    jmp tail
    ; compare with 2000
    set y, 31
    mov isr, y
    set y, 16
    in y, 6
    mov y, isr
    skip x<y
    jmp gap
    mov crc, crc swap
    mov x, x + crc
    mov crc, x
    mov crc, crc swap
    mget x, mac.rdq
    ljmp place
tail:
    mov x, ~x
    set flag, 6
gap:
    ljmp period

; D = observed start-to-start distance, or to capture end.
; g = clamp above at 500 of D - 11760 + 4. Negative is fatal.
period:
    mov crc, crc swap
    mov x, x + crc
    mov crc, crc swap
    ; 11755 = 11 * 1024 + 15 * 32 + 11
    set y, 11
    mov isr, y
    set y, 15
    in y, 5
    set y, 11
    in y, 5
    mov y, ~isr
    mov x, x + y
    skip !xneg
    jmp bad
    set y, 31
    mov isr, y
    set y, 4
    in y, 4
    mov y, isr
    skip x<y
    mov x, y
    set y, 2
    skip !flag 6
    set y, 3
    mov isr, y
    in x, 14
    mput mac.wr, isr
    skip flag 6
    jmp more
    set x, 0
    mput mac.give, x
    set flag, 3
done:
    jmp done
more:
    ljmp frame
fail:
    ljmp bad

place:
    ; Require a positive rounded advance, then subtract 200 per cell.
    set y, 12
    mov isr, y
    set y, 3
    in y, 3
    mov y, ~isr                 ; -100
    mov x, x + y
    skip !xneg
    jmp fail
    mov y, y + y                ; -200
advance:
    mov isr, x
    set x, 1
    mov x, x + osr
    mov osr, x
    mov x, isr
    mov x, x + y
    skip xneg
    jmp advance
placed:
    ljmp residual

residual:
    mov x, osr
    set y, 25
    mov isr, y
    in null, 1
    mov y, isr
    skip x<y
    jmp fail
    mput mac.mula, x
    ; -196 = ~195
    set y, 24
    mov isr, y
    set y, 3
    in y, 3
    mov y, ~isr
    mput mac.mul, y
    mov crc, crc swap
    set x, 4
    mov x, x + crc
    mov crc, crc swap
    mget y, mac.acc0
    mov x, x + y
    ; residual must fit 9 unsigned bits
    set y, 1
    mov isr, y
    in null, 9
    mov y, isr
    skip x<y
    jmp fail
    mov isr, x
    in osr, 6
    mput mac.wr, isr
    ljmp interval
