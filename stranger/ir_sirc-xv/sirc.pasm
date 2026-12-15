; Sony SIRC, active low. IN_RIGHT, 30 us/tick, TIMEOUT = 49.
.program sirc
.trap finish
.wrap_target
    wait 0 pin 0             ; start burst after idle
    set x, 6
    set y, 1
    wait 1 pin 0             ; first space

; On each new mark sample 29 ticks later. A long mark still reads zero.
; Save the seven command bits, corrected for polarity, in OSR[15:9].
command:
    wait 0 pin 0 [28]
    in pins, 1
    wait 1 pin 0
    jmp x--, command
    mov osr, ~isr
    set x, 7

; Count the frame bits in X. Only a long space can end this loop.
payload:
    wait 0 pin 0 timeout [28]
    in pins, 1
    mov x, x + y
    wait 1 pin 0
    jmp payload

; The newest 5, 8 or 13 bits are at the top of ISR. Shift them down
; by 11, 8 or 3 respectively, discarding the old command bits.
finish:
    mov isr, ~isr
    set y, 15
    skip x==y
    in null, 3
    set y, 20
    skip x==y
    in null, 8
    push block               ; address, with extension above it for SIRC20
    mov isr, osr
    in x, 9                  ; [15:7] bit count, [6:0] command
    push block
.wrap
