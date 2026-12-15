.program dali_tx
; DALI forward-frame transmitter (controller side), active-low line:
; idle high, bit 1 = low half then high half, bit 0 = high half then low half.
; Frame: start bit (1), 16 data bits MSB first, then the line idles high.
; One half bit (1 Te) = 32 ticks. CLKDIV = 650 -> 651 clocks/tick,
; 32 * 651 = 20832 clocks = 416.64 us at 50 MHz.
; Config: out_base = set_base = DALI pin, out_count = 1, set_count = 1,
;         MSB-first OUT (out_right = 0). Host drives the pin high first.
; Each TX FIFO word is one forward frame: (address byte << 8) | data byte.
.wrap_target
    pull                    ; wait for a frame (line idles high)
    set pins, 0      [31]   ; start bit, first half: 32 ticks low
    set pins, 1      [29]   ; start bit, second half: 30 ...
    set y, 15               ; ... + 1 ...
bit:
    out x, 1                ; ... + 1 = 32 (same for each bit's 2nd half)
    mov pins, ~x     [31]   ; first half: inverse of the bit, 32 ticks
    mov pins, x      [29]   ; second half: the bit, 30 ...
    jmp y--, bit            ; ... + 1 (+ out above) = 32
    nop                     ; last bit: + 1 (nop) = 32
    set pins, 1             ; back to idle (stop bits)
    set y, 23
gap:
    jmp y--, gap     [31]   ; 24 * 32 ticks = 24 Te of idle (>= 22 Te settling)
.wrap
