.program uart_tx_min
; 8N1 UART transmitter, LSB first, 8 ticks per bit: the shipped uart_tx
; (6 words) in 5, same waveform and latency. Firmware only (frozen v4 chip).
; Provenance: derived by hand during the superoptimiser work
; (tools/superopt), then CHECKED, not proved: a bounded z3 check against the
; UART spec (every pair of bytes at the listed push timings, two frames, no
; induction: superopt.py uart_tx --check), a 1.1M-tick run on the model
; beside uart_tx (identical after the first 2000 ticks, up to latency), and
; the uart_tx / uart_tx_timing / uart_loopback scenarios. The shipped
; uart_tx RTL proof (formal/superopt/run.sh) was started but stopped at
; step 108 of 110 with no failure and no cover run: it is NOT complete.
;
;   CLKDIV = clk / (8 * baud) - 1
; Config: out_base = set_base = TX pin, set_count = 1, out_right, and
; PULL_THRESH = 8 instead of X = 7: `jmp !osre` loops until the OSR has
; shifted out 8 bits, so no bit counter (and no `set x, 7` reload) is needed.
; Host: drive TX high (PIN_SET) before starting. Each TX FIFO word sends its
; low byte.
.wrap_target
    pull                    ; wait for a byte (line idles high)
    set pins, 0      [7]    ; start bit
bitloop:
    out pins, 1      [6]    ; data bit
    jmp !osre, bitloop      ; 8 bits (PULL_THRESH = 8)
    set pins, 1      [6]    ; stop bit (7 ticks here + 1 for the pull = 8)
.wrap
