.program dat
; Engine 2. CLK = IN_BASE (8), DAT = JMP_PIN (9).
; The runner holds its first and last samples. Check both, using a TX
; word from the host to wake the monitor after capture.
    mov x, pins
    skip xodd
    jmp start
bad:
    set flag, 5
falling:
    jmp sample
start:
    jmp pin, bad
listen:
    wake txdata
    wait any edge 1
changed:
    ; At edge+1, flag 7 rejects transitions through fall+19.
    skip !flag 7
    jmp bad
sample:
    jmp pin, hi4
    ; Samples 4 to 18. Restart the setup check on another change.
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    jmp pin, changed
    mov x, pins            ; edge+19, check CLK
    jmp check
hi4:
    jmp pin, hi5
    jmp falling
hi5:
    jmp pin, hi6
    jmp falling
hi6:
    jmp pin, hi7
    jmp falling
hi7:
    jmp pin, hi8
    jmp falling
hi8:
    jmp pin, hi9
    jmp falling
hi9:
    jmp pin, hi10
    jmp falling
hi10:
    jmp pin, hi11
    jmp falling
hi11:
    jmp pin, hi12
    jmp falling
hi12:
    jmp pin, hi13
    jmp falling
hi13:
    jmp pin, hi14
    jmp falling
hi14:
    jmp pin, hi15
    jmp falling
hi15:
    jmp pin, hi16
    jmp falling
hi16:
    jmp pin, hi17
    jmp falling
hi17:
    jmp pin, hi18
    jmp falling
hi18:
    jmp pin, hi19
    jmp falling
hi19:
    mov x, pins
check:
    skip !xodd
    jmp bad
    set flag, 6
    skip txdata
    jmp listen
done:
    ljmp pin, bad
stop:
    jmp stop
