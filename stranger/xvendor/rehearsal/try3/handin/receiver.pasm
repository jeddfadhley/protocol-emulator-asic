.program wiegand
.trap finish

; IN_BASE = DATA0, JMP_PIN = DATA1. Autopush every 16 bits, MSB first.
.wrap_target
    set x, 0                ; actual bit count
    set y, 1
    wake !pin
    wait 0 pin 0            ; either line low, no timeout before first bit
sample:
    in pins, 1              ; DATA0 is low for zero, high for one
    mov x, x + y
    wait 1 pin 0
    wait 1 pin 1            ; both released before looking for another bit
    wake !pin
    wait 0 pin 0 timeout    ; 30 ms of idle ends a frame
    jmp sample

; Each frame occupies three words: 40 data bits (zero padded), 8 length bits.
finish:
    set y, 20
    mov y, y + y
check:
    jmp x!=y, pad
    in x, 8                 ; final autopush clears ISR for next frame
.wrap

pad:
    in null, 1
    jmp y--, check          ; Y > X, so always taken
