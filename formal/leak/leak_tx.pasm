.program leak_tx
; Negative control for the pad proof (formal/ni_leak.sh). NOT constant time,
; on purpose: one data bit picks a branch, and the branch moves the next edge.
; Same pin and configuration as uart_tx (TX on pin 8, set_base = out_base).
.wrap_target
    pull                    ; a byte from the host (its value is data)
    out x, 1                ; its low bit
    jmp !x, low             ; data-dependent branch
    set pins, 1      [3]    ; bit 1: four ticks high
low:
    set pins, 0             ; then low: this edge moves with the bit
.wrap
