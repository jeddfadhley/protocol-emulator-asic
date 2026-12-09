.program uart_tx_branchy
; NOT a shipped program. A UART transmitter written the way firmware usually is: test each bit, then branch.
; Used only by docs/site/scrolly_trace.py for the write-up's opening figure, as the baseline beside uart_tx.pasm.
; The two arms take different numbers of ticks (8 for a 0 bit, 9 for a 1 bit), so every 1 bit sent makes the
; following edges one tick late. The assembler's timing pass flags it.
; Config as uart_tx: out_base = set_base = TX pin, set_count = 1, out_right; X = 7.
.wrap_target
    pull                    ; wait for a byte
    set pins, 0      [5]    ; start bit
bitloop:
    out y, 1                ; take the next bit
    jmp !y, zero            ; branch on the data
    set pins, 1      [4]
    jmp next
zero:
    set pins, 0      [4]
next:
    jmp x--, bitloop
    set pins, 1      [5]    ; stop bit
    set x, 7
.wrap
