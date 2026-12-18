.program uart_rx_glitch
; uart_rx with a start-bit check: the same receiver (8N1, LSB first, 8 ticks
; per bit, byte in bits [7:0], low stop bit -> flag 0 and no byte), but after
; the falling edge it waits to the middle of the start bit (tick 4) and checks
; the line is still low. If it is high again, the low was a glitch shorter
; than half a bit: no byte, back to waiting. The data samples stay at ticks
; 12, 20 ... 68, the stop sample at 76, and the wait re-arms at tick 79, as in
; uart_rx. 12 words instead of 11.
; Config: in_base = jmp_pin = RX pin, in_right (as uart_rx).
.define FRAME_ERR 0
start:
    wait 0 pin 0     [3]    ; falling edge of the start bit, then ticks 1-3
    jmp pin, start          ; tick 4, mid start bit: high again = glitch
    set x, 7         [6]    ; ticks 5-11; tick 12 is mid data bit 0
bitloop:
    in pins, 1
    jmp x--, bitloop [6]
    jmp pin, good           ; stop bit should be high
    set flag, FRAME_ERR
    mov isr, null
    wait 1 pin 0            ; wait for the line to go idle
    jmp start
good:
    in null, 8              ; move the byte down to bits [7:0]
    push noblock
