.program stuff
; Read a byte and its check marker together. Signal the turn engine
; once per frame (flag 2), then queue one command at a time (flag 1).
; Keep each command stable while the slower reader extracts direction.
.wrap_target
    wait 1 flag 0
    mov osr, pins
    set flag, 2
    set y, 2
    jmp bit
next_byte:
    wait 1 flag 0
    mov osr, pins
bit:
    out x, 1
    jmp !x, zero
one:
    set y, 2
    set pins, 1
    set flag, 1
    wait 0 flag 1 [10]
    jmp sent
zero:
    set pins, 0
    set flag, 1
    wait 0 flag 1 [10]
    jmp y--, sent
    jmp one                  ; third zero, stuff even at end of C
sent:
    jmp !osre, bit
    out x, 1                 ; bit 8 = check marker
    jmp !x, next_byte
    set x, 3
    set pins, 0
close:
    set flag, 1
    wait 0 flag 1 [10]
    jmp x--, close
    set pins, 2              ; park from the current state
    set flag, 1
    wait 0 flag 1 [10]
.wrap
