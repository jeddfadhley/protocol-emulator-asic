.program uart_tx_bridge
; uart_tx, fed by another engine through the packet RAM: wait for its flag
; (1, then 2, alternately), drop the 4 pad words that end the previous
; frame, then send the low byte of every word, up to and including the
; status word (bit 15 set), and wait again. docs/can-uart-bridge.md.
; 8N1, LSB first, 8 ticks a bit: CLKDIV = clk / (8 * baud) - 1.
; Config: out_base = set_base = TX pin, set_count = 1, out_right.
; Host: drive TX high (PIN_SET, PIN_OE) before starting.
next:
    mov x, isr                    ; ISR: 0 before an even frame, ~0 before odd
    mov isr, ~isr
    jmp !x, even
    wait 1 flag 2
    jmp go
even:
    wait 1 flag 1
    nop                           ; (both paths take the same ticks)
go:
    pull                          ; the 4 pads
    pull
    pull
    pull
byte:
    pull
    set pins, 0             [6]   ; start bit (8 ticks with the set below)
    set y, 7
bit:
    out pins, 1                   ; LSB first
    jmp y--, bit            [6]
    set pins, 1             [4]   ; stop bit: 5 + 2 below + the pull = 8 ticks
    mov x, osr                    ; the high byte: 0 for data, 0xFF for status
    jmp !x, byte
    jmp next
