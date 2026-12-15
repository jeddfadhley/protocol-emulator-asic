.program fields
; Engine 1. Flag 0 strobes a bit, flag 1 holds its value.
; IN shifts right. OSR supplies a constant one for the conditional INs.
    mov osr, ~null
.wrap_target
    wait 1 flag 0           ; start zero
    set x, 2
command:
    wait 1 flag 0
    skip !flag 1
    in osr, 1
    skip flag 1
    in null, 1
    jmp x--, command
    in null, 13             ; C0 now at bit 0
    mov y, isr
    push
    wait 1 flag 0           ; command parity

    set x, 1                ; read
    skip x!=y
    jmp address
    set x, 2                ; write
    jmp x!=y, data
address:
    set x, 3
addr_bit:
    wait 1 flag 0
    skip !flag 1
    in osr, 1
    skip flag 1
    in null, 1
    jmp x--, addr_bit
    in null, 12
    push
    wait 1 flag 0           ; two reserved zeros and parity
    wait 1 flag 0
    wait 1 flag 0
    set x, 1
    skip x!=y
    jmp done                ; read ends here, even if parity was one

data:
    set y, 3
row:
    set x, 7
data_bit:
    wait 1 flag 0
    skip !flag 1
    in osr, 1
    skip flag 1
    in null, 1
    jmp x--, data_bit
    wait 1 flag 0           ; row parity
    push iffull             ; pairs of rows, low word first
    jmp y--, row

    set x, 8
trailer:
    wait 1 flag 0           ; eight column parities and final zero
    jmp x--, trailer
done:
    clr flag, 2             ; suppress bit strobes up to next FFS
.wrap
