; Engine 1. ISR between symbols = number of non-END pairs still
; allowed. CRC_X holds the pending symbol, since it could be CHECK.
.program pairs
.wrap_target
frame:
    set x, 31
    mov crc, ::x              ; init 31 << 11
    set x, 26
    mov isr, x
    clr flag, 6               ; no pending symbol
pair:
    wait 1 flag 3
    set x, 0
    set y, 1
    skip !flag 0
    mov x, x + y
    mov y, y + y
    skip !flag 1
    mov x, x + y
    mov y, y + y
    skip !flag 2
    mov x, x + y
    clr flag, 0
    clr flag, 1
    clr flag, 2
    mov x, x + x
    mov y, x
    mov x, x + x
    mov x, x + y              ; 6a
    wait 1 flag 3
    set y, 1
    skip !flag 0
    mov x, x + y
    mov y, y + y
    skip !flag 1
    mov x, x + y
    mov y, y + y
    skip !flag 2
    mov x, x + y              ; 6a + b
    clr flag, 0
    clr flag, 1
    clr flag, 2
    set y, 16
    mov y, y + y
    skip x<y
    jmp control
    mov y, isr
    jmp !y, bad
    jmp y--, symbol
bad:
    set flag, 7
    wait 0 flag 7
control:
    mov osr, y
    set y, 3
    mov y, y + osr
    jmp x!=y, bad             ; 32..34 reserved
    set flag, 4               ; END, start gap guard
    ljmp finish
symbol:
    mov crc, crc swap
    mov isr, crc
    mov crc, x
    mov crc, crc swap
    skip !flag 6
    push
    set flag, 6
    mov isr, x
    in null, 11
    mov osr, isr
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    mov isr, y
    ljmp pair
finish:
    mov x, isr
    set y, 25
    skip x<y                  ; 26 - pairs must be <= 24
    jmp error
    mov x, crc                ; includes CHECK, require zero residue
    jmp !x, valid
error:
    set flag, 7
    wait 0 flag 7
valid:
    mov isr, ~null            ; separate confirmed messages
    push
    clr flag, 5               ; no open frame
.wrap
