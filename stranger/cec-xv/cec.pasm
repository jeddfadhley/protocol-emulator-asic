.program cec
; IN_BASE and JMP_PIN = 8 (ui_in[0]). One tick = 35 us.
.wrap_target
start:
    wait 0 edge 0 [29]
    nop           [29]
    jmp pin, start       ; only a start pulse is still low at 2.10 ms
block:
    set x, 8             ; eight data bits, then EOM
bitloop:
    wait 0 edge 0 [29]   ; lock to each falling edge
    in pins, 1           ; 30 ticks later, high = 1
    jmp x--, bitloop

    mov x, isr           ; save EOM in X bit 0 before PUSH clears ISR
    push block           ; bits 8:1 = byte, bit 0 = end of frame
    wait 0 edge 0        ; consume ACK falling edge, ignore its width
    skip xodd            ; EOM wraps to start
    jmp block
.wrap
