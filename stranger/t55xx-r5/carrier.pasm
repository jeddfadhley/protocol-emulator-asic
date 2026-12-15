.program t55xx_carrier
; Engine 0, CLKDIV 7 (one tick = 8 clocks = 160 ns at 50 MHz).
; The 125 kHz field on pin 8 (SET_BASE 8, SET_COUNT 1): one period = 50 ticks
; = 400 clocks = 8 us = 1 FC, high 25 ticks, low 25 ticks.
; Flag 0 set (by the sequencer, engine 1) = gap: the rising edge of the next
; period is cancelled, so the whole period stays low.
; Flag 1 is raised once per period, just after the (possible) rising edge:
; the sequencer counts carrier periods with it.
.wrap_target
    skip flag 0             ; 1 tick : gap requested -> cancel the next set
    set pins, 1             ; 1 tick : rising edge (start of the high half)
    set flag, 1      [23]    ; 24 ticks: period tick for the sequencer
    set pins, 0     [23]    ; 24 ticks: falling edge, low half (+ skip = 25)
.wrap
