.program vpw
.trap eof

; Engine 0, one tick per us. IN_BASE = 8 (ui_in[0]), MSB first,
; autopush every 8 bits. Only the wait inside the frame can time out.
.wrap_target
    wait 1 pin 0              ; SOF rises out of idle
    wait 0 pin 0 [6]          ; first passive bit begins, match loop latency

symbol:
    mov x, ~time              ; tick 7 after the start of this symbol
    wait any edge 0 timeout   ; arm at tick 8, trap at 8 + 232 = 240
    mov x, x + time           ; tick 1 after the edge: X = width - 7
    mov osr, pins             ; long: bit equals the new level
    skip x>=y                 ; Y = 96 - 7
    mov osr, ~pins            ; short: bit is the inverse of the new level
    in osr, 1                 ; use only bit 0 of the rotated input
    jmp symbol

eof:
    mov isr, ~null            ; 0xffff, distinct from every byte incl. CRC
    push block
.wrap
