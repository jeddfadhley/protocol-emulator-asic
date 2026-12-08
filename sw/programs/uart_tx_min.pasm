.program uart_tx_min
; 8N1 UART transmitter, LSB first, 8 ticks per bit: the shipped uart_tx
; (6 words) in 5, same waveform and latency. Firmware only (frozen v4 chip).
; Provenance: derived by hand during the superoptimiser work
; (tools/superopt), then checked: the shipped uart_tx's RTL proof, unchanged
; (formal/superopt/run.sh: yosys-smtbmc + yices on the real engine RTL,
; 110 clocks, every byte value pushed at any time, plus the cover run showing
; a whole frame is reached) PASSES; also a bounded z3 check against the UART
; spec, a 1.1M-tick run on the model beside uart_tx, and the uart_tx /
; uart_tx_timing / uart_loopback scenarios. Like the shipped proof it is
; bounded (110 clocks from reset), not inductive.
; Whether 4 words could do it is OPEN: the 4-word searches were stopped at
; their 90-minute caps (tools/superopt/RESULTS.txt).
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
    out pins, 1      [5]    ; data bit
    jmp !osre, bitloop [1]  ; two ticks on either outcome; 6 + 2 per bit (PULL_THRESH = 8)
    set pins, 1      [6]    ; stop bit (7 ticks here + 1 for the pull = 8)
.wrap
