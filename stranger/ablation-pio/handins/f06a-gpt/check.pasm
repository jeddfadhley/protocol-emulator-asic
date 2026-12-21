.program check
.wrap_target
    set x, 22
    mov isr, x
    in isr, 2                  ; 10110 followed by 10 gives seed 0x5a
    set y, 15                  ; remaining payload allowance
next:
    wait 1 flag 2
    jmp pin, check
    jmp y--, payload
bad:
    set flag, 7
payload:
    ; Two copies of c. Skip the top bit, then take eight bits
    ; (PULL_THRESH = 9) to get rotl8(c, 1).
    in isr, 8
    mov osr, isr
    out null, 1
    mov isr, null
bit:
    ; Both paths take six ticks. Invert for a one on uio[2].
    out x, 1
    wait 1 flag 3
    jmp pin, invert
    jmp append
invert:
    mov x, ~x
append:
    in x, 1
    jmp !osre, bit
    jmp next
check:
    ; Require at least one payload byte.
    set x, 15
    jmp x!=y, compare
    jmp bad
compare:
    ; Receive the check without feeding it back through the rotation.
    mov x, isr
    mov isr, null
    set y, 7
read:
    wait 1 flag 3
    in pins, 1
    jmp y--, read
    mov y, isr
    jmp x!=y, bad
    clr flag, 6
.wrap
