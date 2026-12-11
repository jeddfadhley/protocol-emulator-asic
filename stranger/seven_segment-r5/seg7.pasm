; seven_segment: direct drive of one common-anode digit on uio pins 0-7.
; CLKDIV = 999: one tick = 1000 clocks = 20 us at 50 MHz.
; OUT_BASE = 0, OUT_COUNT = 8. Lines idle high (blank); a lit segment is LOW.
.program seg7
.wrap_target
    pull block              ; wait for a pattern (bit i set = segment i lit)
    mov pins, ~osr   [31]   ; all 8 lines blank -> pattern on one clock (lit = 0)
    nop              [23]   ; show: 32 + 24 = 56 ticks = 56,000 clocks (1.12 ms)
    mov pins, ~null  [15]   ; all 8 lines back to high on one clock
                            ; blank: 16 ticks here + 1 for the pull = 17,000 clocks
.wrap
