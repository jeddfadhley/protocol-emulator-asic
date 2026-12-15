.program display
; Y remembers the last pattern, initially blank. IN_BASE = 8.
.wrap_target
sample:
    mov osr, pins       ; one snapshot, starting at ui_in[0]
    out x, 4            ; a b c d, low bit first
    out null, 3         ; discard the host SPI pins
    out isr, 4          ; e f g dp across the pin 15 -> 0 boundary
    in x, 4             ; shift ISR left and append a b c d
    mov x, isr
    jmp x!=y, changed
    jmp sample
changed:
    mov y, x            ; remember even a short blank between repeats
    jmp !x, sample
    push block
.wrap
