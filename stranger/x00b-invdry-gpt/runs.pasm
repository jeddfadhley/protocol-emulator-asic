; Engine 0. One tick per sample. Y starts at -220, CRC and CRC_X
; hold -68 and -108 (no CRC stepping on this engine).
.program runs
.define BIT 0
.define READY 1
.define LAST 2
.define SECOND 3
.define THIRD 4
.define BUSY 5
.define BAD 6
.trap error

    mov osr, y
.wrap_target
    wait 0 pin 0                ; unbounded initial or inter-frame idle
    mov x, ~time
    set flag, BUSY
    mov x, x + osr
    wait 1 pin 0 timeout
    mov isr, ~time              ; save start of first TICK
    mov x, x + time             ; START duration - 220, unsigned
    set y, 21
    mov y, y + y
    jmp y--, start_check        ; 41
start_check:
    skip x<y
    jmp error
    clr flag, SECOND
    clr flag, THIRD

; For every run, ~TIME at edge+1 plus TIME at next edge+2
; gives its exact duration modulo 65536. Keep the next ~TIME in ISR.
tick:
    mov x, isr
    wait 0 pin 0 timeout
    mov isr, ~time
    mov x, x + time
    mov x, x + crc              ; width - 68
    set y, 25
    skip x>=y
    jmp one
    set y, 19
    mov y, y + y
    mov x, x + y                ; width - 30
    set y, 21
    skip x<y
    jmp error
    clr flag, BIT
    jmp send
one:
    set flag, BIT
send:
    set flag, READY

; Check only the window for the expected TOCK. Counts cycle across
; byte boundaries. Unsigned subtraction rejects underflow too.
    mov x, isr
    wait 1 pin 0 timeout
    mov isr, ~time
    mov x, x + time
    skip !flag SECOND
    jmp two
    skip !flag THIRD
    jmp three
    set y, 29
    mov y, ~y
    mov x, x + y                ; width - 30
    set flag, SECOND
    set y, 21
    jmp check
two:
    clr flag, SECOND
    set flag, THIRD
    mov x, x + crc              ; width - 68
    jmp wide
three:
    clr flag, THIRD
    mov crc, crc swap
    mov x, x + crc              ; width - 108
    mov crc, crc swap
wide:
    set y, 25
check:
    skip x<y
    jmp error
    skip flag LAST
    jmp tick
    clr flag, LAST              ; engine 1 checks the idle interval
.wrap
error:
    set flag, BAD
    jmp error
