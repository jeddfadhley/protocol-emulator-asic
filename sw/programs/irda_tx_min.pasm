.program irda_tx_min
; IrDA SIR transmitter: the shipped irda_tx (8 words) in 7, same waveform
; and the same 3-tick latency. Firmware only (frozen v4 chip).
; Provenance: derived by hand during the superoptimiser work (the same
; PULL_THRESH trick as uart_tx_min) and CHECKED, not proved, by the tool
; (superopt.py irda_tx --check: bounded z3 check, model.py replay, 1.1M-tick
; differential run vs irda_tx, the irda scenarios). Whether 6 words could
; do it is OPEN: the 6-word search was stopped at its 90-minute cap
; (tools/superopt/RESULTS.txt).
;
; One bit is 16 ticks; a 0 bit (and the start bit) is a 3-tick flash at the
; start of its slot, a 1 bit is dark: CLKDIV = clk / (16 * baud) - 1.
; Pins: LED = out_base = set_base (1 = light), out_count = 1, set_count = 1.
; Config: out_right (LSB first), PULL_THRESH = 9 (instead of Y = 8):
; `jmp !osre` loops while fewer than 9 bits have been shifted out, so the
; loop runs 9 times (start bit + 8 data bits) with no counter register.
.wrap_target
    pull                    ; wait for a byte (LED dark)
    set x, 0                ; the start bit is a 0
bit:
    mov pins, ~x     [2]    ; ticks 0-2: lit for a 0, dark for a 1
    set pins, 0             ; tick 3: dark for the rest of the bit
    out x, 1         [5]    ; the next data bit
    jmp !osre, bit   [5]    ; 3 + 1 + 6 + 6 = 16 ticks
    nop              [13]   ; stop bit: 14 ticks here + pull, set = 16
.wrap
