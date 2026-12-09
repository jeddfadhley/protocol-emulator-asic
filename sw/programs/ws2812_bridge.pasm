.program ws2812_bridge
; ws2812, fed by another engine through the packet RAM: wait for its flag
; (1, then 2, alternately), drop the 4 pad words that end the previous
; frame, then send 8 M bits and wait again.
; 10 ticks per bit: CLKDIV 5 at 50 MHz (1.2 us bits).
; Config: side_base = data pin, autopull, shift left, pull_thresh 8 (one
; GRB byte per word in bits [15:8]). The host sets the CRC register to
; 8 M - 1. The line stays low between frames, which latches the LEDs.
.side_set 1
next:
    mov x, isr          side 0      ; ISR: 0 before an even frame, ~0 before odd
    mov isr, ~isr       side 0
    jmp !x, even        side 0
    wait 1 flag 2       side 0
    jmp go              side 0
even:
    wait 1 flag 1       side 0
    nop                 side 0      ; (both paths take the same ticks)
go:
    out null, 16        side 0      ; the 4 pads
    out null, 16        side 0
    out null, 16        side 0
    out null, 16        side 0
    mov y, crc          side 0      ; bits to send - 1
bitloop:
    out x, 1            side 0 [2]  ; low tail of the previous bit
    jmp !x, zero        side 1 [1]  ; high for 2 ticks
    jmp y--, bitloop    side 1 [4]  ; a 1: stay high 5 more
    jmp next            side 0
zero:
    jmp y--, bitloop    side 0 [4]  ; a 0: go low early
    jmp next            side 0
