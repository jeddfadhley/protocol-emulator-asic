.program edges
; The band's pin player (engines 0 and 1): true simultaneous voices, one pin
; each. Every word is one stretch of a mixed square-wave pattern:
;   [15:12] the 4 pins' levels for this stretch (one bit per voice)
;   [11:0]  X: the stretch lasts X + 3 ticks (3 to 4,098 ticks)
; The host (sw/pemu/band.py) merges all the voices' edges into these words, so
; every pin is its own steady note and never an arpeggio. Three instructions a
; word; the shortest stretch is 3 ticks (CLKDIV 49: 3 us).
; Config: out_base = the first of the 4 pins, AUTOPULL, PULL_THRESH 16. If the
; FIFO runs dry the pins hold their last levels (the host ends with 0).
.wrap_target
    out pins, 4
    out x, 12
wait:
    jmp x--, wait
.wrap
