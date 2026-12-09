; UART transmitter, 8 data bits, no parity, 1 stop bit (8N1), LSB first.
; One bit = 8 ticks; CLKDIV = clk / (8 * baud) - 1.
; Host config: OUT_BASE = SET_BASE = TX pin, OUT_COUNT = 1, SET_COUNT = 1,
; SHIFT.OUT_RIGHT (LSB first), no autopull. Each TX FIFO word carries one
; byte in bits 7..0. The host sets the TX pin high (idle) before starting.
.program uart_tx_8n1
.wrap_target
    pull                    ; wait for a byte; line stays high (idle/stop)
    set pins, 0      [6]    ; start bit: 7 ticks ...
    set x, 7                ; ... + 1 = 8
bitloop:
    out pins, 1             ; data bit: 1 tick ...
    jmp x--, bitloop [6]    ; ... + 7 = 8
    set pins, 1      [6]    ; stop bit: 7 ticks + 1 for the next pull = 8
.wrap
