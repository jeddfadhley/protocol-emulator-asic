.program em4305_carrier
; Engine 0: the 125 kHz field on pin 8 (uo_out[0]).
; CLKDIV 99: one tick = 100 clocks = 2 us at 50 MHz; this loop = 4 ticks = 8 us
; = one RF period. SET_BASE 8, SET_COUNT 1.
; Flag 1 (set by engine 1) = "field off": the check at t0 then cancels the
; rising edge, so the whole period stays low. Flag 0 is raised once per
; period, as engine 1's period tick.
.wrap_target
    skip flag 1         ; t0   field off this period? cancel the rising edge
    set pins, 1         ; t1   high half: t1..t3 = 200 clocks
    set flag, 0          ; t2   period tick for engine 1
    set pins, 0         ; t3   low half: t3..next t1 = 200 clocks
.wrap
