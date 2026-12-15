.program swim
; Engine 0, IN_BASE = 8 (ui_in[0]), CLKDIV = 0, shift left.
; Discard the entry low, the eight pulse lows and the sync low.
    set x, 9
preamble:
    wait 0 pin 0
    wait 1 pin 0
    jmp x--, preamble

.wrap_target
command:
    wait 0 edge 0           ; host start
    set x, 2
cmd_bit:
    wait 0 edge 0 [31]
    nop [31]
    in pins, 1              ; +64 clocks from this bit's falling edge
    jmp x--, cmd_bit
    wait 0 edge 0           ; parity
    wait 0 edge 0           ; ACK
    mov y, isr
    push block              ; command code, also clears ISR
    jmp !y, command         ; SRST ends here

    set y, 0                ; first byte is N
byte_frame:
    wait 0 edge 0           ; start from either side
    set x, 7
byte_bit:
    wait 0 edge 0 [31]
    nop [31]
    in pins, 1
    jmp x--, byte_bit
    wait 0 edge 0           ; parity
    wait 0 edge 0           ; ACK
    jmp !y, length
    push block              ; address or data byte, in wire order
    jmp y--, remaining      ; Y was nonzero
length:
    mov y, isr
    push block              ; N
    set x, 3
    mov y, y + x            ; three address bytes and N data bytes
remaining:
    jmp !y, command
    jmp byte_frame
.wrap
