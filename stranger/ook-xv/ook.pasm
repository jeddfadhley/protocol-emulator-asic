.program ook
.trap end_frame

; IN_BASE = 8 (ui_in[0]), 1 tick = 1000 clocks.
; Start in idle low. Each preamble 1 has a rising and a falling edge.
    set x, 23
preamble:
    wait 1 pin 0
    wait 0 pin 0
    jmp x--, preamble

; 1 -> 0 -> 1 -> 0 -> 1 has no bit-boundary transitions.
; These are precisely the four sync midpoints.
    wait 1 pin 0
    wait 0 pin 0
    wait 1 pin 0
    wait 0 pin 0 [31]
    set x, 3 [3]

; Arm after any boundary edge, before the next midpoint. Invert
; the new level (fall = 1). IN_RIGHT packs the first bit as the LSB.
bit_loop:
    wait any edge 0 timeout
    mov y, ~pins
    in y, 1 [31]
    jmp x--, bit_loop
    in null, 12             ; right-align nibble, autopush at 16 bits
    set x, 3
    jmp bit_loop

; Silence after the checksum. The next word cannot be a nibble.
end_frame:
    mov isr, ~null
    push block
