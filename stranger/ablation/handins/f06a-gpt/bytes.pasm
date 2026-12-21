.program bytes
; Engine 0. Left shifts, PULL_THRESH=8 for the XOR loop.
; MAC A=1, ACC counts payload bytes. Y holds the running check.
    set x, 1
    mput mac.mula, x
reset:
    mov isr, null
    mput mac.mul, isr
    set x, 5
    in x, 4
    set x, 10
    in x, 4
    mov y, isr
    set x, 1
    mov isr, x
next_symbol:
    wait 1 flag 3
    skip !flag 4
    jmp bad
append:
    ; A leading one in ISR marks the current bit count.
    set x, 0
    skip !flag 2
    set x, 1
    in x, 1
    set x, 0
    skip !flag 1
    set x, 1
    in x, 1
    set x, 0
    skip !flag 0
    set x, 1
    in x, 1
    clr flag, 2
    clr flag, 1
    clr flag, 0
    mov osr, isr
    out x, 8
    jmp !x, next_symbol
    ; The marker is at bit 8, 9 or 10. Separate the byte from the
    ; 0, 1 or 2 bits following it, putting a new marker before them.
    mov osr, isr
    out x, 7
    jmp !x, eight
    mov osr, isr
    out x, 6
    jmp !x, nine
    out x, 8
    mov osr, isr
    mov isr, ~null
    in null, 15
    mov isr, ::isr
    in osr, 2
    ljmp complete
nine:
    mov osr, isr
    out null, 7
    out x, 8
    mov osr, isr
    mov isr, ~null
    in null, 15
    mov isr, ::isr
    in osr, 1
    ljmp complete
eight:
    out null, 1
    out x, 8
    mov isr, ~null
    in null, 15
    mov isr, ::isr
    ljmp complete
bad:
    set flag, 5
halt:
    jmp halt
complete:
    ; Wait for lookahead. X=byte, Y=check, ISR=marked residue.
    wait 1 flag 3
    skip !flag 4
    jmp trailer
    mov osr, isr
    mov isr, x
    push
    ; High byte of Y becomes rotl8(check,1).
    mov isr, y
    in y, 8
    mov y, isr
    mov y, y + y
    in x, 8
    in null, 8
    mov x, isr
    mov isr, osr
    mov osr, x
    mov x, y
    set y, 1
    mput mac.macc, y
xor_bit:
    out y, 1
    skip !xneg
    mov y, ~y
    in y, 1
    mov x, x + x
    jmp !osre, xor_bit
    ; Split marked residue and new checksum.
    mov osr, isr
    out isr, 8
    out y, 8
    mget x, mac.acc0
    mov osr, y
    set y, 16
    skip x<y
    jmp fail
    mov y, osr
    ljmp append
trailer:
    jmp x!=y, fail
    mget x, mac.acc0
    jmp !x, fail
    ; Legal residues with zero padding are exactly 1, 2, 4.
    mov x, isr
    set y, 1
    skip x!=y
    jmp good
    set y, 2
    skip x!=y
    jmp good
    set y, 4
    jmp x!=y, fail
good:
    mov isr, ~null
    push
    ljmp reset
fail:
    ljmp bad
