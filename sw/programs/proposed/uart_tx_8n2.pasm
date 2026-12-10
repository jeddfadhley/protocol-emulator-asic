.program uart_tx_8n2
; PROPOSED (spec audit, docs/spec-audit.md): not shipped, for review.
; uart_tx with two stop bits (8N2), the character Modbus RTU requires when
; no parity is used (Modbus over Serial Line V1.02, 2.5.1). A frame fed by
; DMA then needs no host pacing to keep the second stop bit.
; 8N2 UART transmitter, LSB first. One bit lasts 8 ticks:
;   CLKDIV = clk / (8 * baud) - 1
; Config: out_base = set_base = TX pin, set_count = 1, out_right.
; Host: drive TX high (PIN_SET) before starting; set X = 7.
; Each TX FIFO word sends its low byte.
.wrap_target
    pull                    ; wait for a byte (line idles high)
    set pins, 0      [7]    ; start bit
bitloop:
    out pins, 1             ; data bit
    jmp x--, bitloop [6]
    set pins, 1      [13]   ; 2 stop bits (14 ticks here + 2 below = 16)
    set x, 7
.wrap
