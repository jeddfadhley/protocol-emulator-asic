.program fields
; Engine 1. Flag 2 publishes one digit, flag 3 ends the frame.
; X = weighted sum, Y = 2*i + 1, ISR = current field (MSB first).
; OUT counts digits up to 6, starting at 4 for the two-digit channel.
; CRC saves the sum before the current field, CRC_X holds ~k.
frame:
    mov isr, null
    mov crc, null
    mov crc, crc swap
    set x, 0
    set y, 1
    mov osr, null
    out null, 4
digit:
    wake flag 3
    wait 1 flag 2
    skip !flag 3
    jmp finish

    ; Y is odd, so IN Y,1 appends a one. Add Y once per unit
    ; of the digit, including tentative check digits.
    skip !flag 1
    mov x, x + y
    skip !flag 1
    mov x, x + y
    skip !flag 1
    in y, 1
    skip flag 1
    in null, 1
    clr flag, 1
    skip !flag 0
    mov x, x + y
    skip !flag 0
    in y, 1
    skip flag 0
    in null, 1
    clr flag, 0

    mov y, ~y
    jmp y--, once
once:
    jmp y--, twice
twice:
    mov y, ~y                   ; weight += 2
    out null, 1
    jmp !osre, digit
    push                        ; complete channel or value, clears ISR
    mov crc, x                  ; checkpoint before possible check digits
    mov crc, crc swap
    mov x, crc
    jmp x--, counted            ; header changes 0 to ~0
counted:
    mov crc, x
    mov crc, crc swap
    set x, 4
    mov osr, x                  ; 4 >> digits = 1 only after two
    mov x, crc
    jmp digit

finish:
    clr flag, 3
    mov x, osr
    set y, 1
    jmp x!=y, bad               ; wrong number of trailing digits
    mov osr, crc
    out x, 4                    ; sum modulo 16
    mov y, isr
    jmp x!=y, bad
    mov crc, crc swap
    mov x, ~crc                 ; k
    jmp !x, bad
    set y, 10
    skip x<y
    jmp bad
    mov isr, x
    push                        ; commit with a count after the fields
    clr flag, 5
    jmp frame
bad:
    set flag, 7
halt:
    jmp halt
