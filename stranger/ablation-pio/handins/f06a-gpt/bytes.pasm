.program bytes
; Receive one bit at a time, holding a complete byte back in OSR.
.wrap_target
byte:
    set y, 7
bit:
    wait 1 flag 1
    set flag, 6                ; checker clears on success
    jmp pin, endmark
    in pins, 1
    jmp y--, bit
    mov x, isr                 ; new complete byte
    jmp !osre, payload
save:
    mov osr, x
    mov isr, null
    jmp byte
payload:
    ; A following byte makes the held byte payload. Report it and
    ; send the same byte on uio[2] with a zero tag for the checker.
    mov isr, osr
    push
    set pins, 0 [1]
send:
    set flag, 2
    out null, 8 [7]
serial:
    ; One bit per six clocks. Flag 3 strobes the checker.
    out pins, 1 [1]
    set flag, 3 [2]
    jmp !osre, serial
    jmp pin, close
    jmp save
endmark:
    ; Only zero padding is legal. Y = 7 - residual bit count,
    ; so at most two bits remain iff it can count down five times.
    mov x, isr
    jmp !x, pad
    set flag, 7
pad:
    set x, 4
test:
    jmp y--, next
    set flag, 7
next:
    jmp x--, test
    set pins, 1 [1]            ; tag the held byte as the check
    jmp send
close:
    ; Frame separator outside the zero-extended byte range.
    mov isr, ~null
    push
.wrap
