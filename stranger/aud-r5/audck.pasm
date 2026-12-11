; AUD clock: engine 0, CLKDIV 0 (one tick = one 20 ns clock), side-set pin 8.
; AUDCK = 2 clocks low, 2 clocks high, forever: 80 ns = 12.5 MHz.
.program audck
.side_set 1
    nop side 0              ; restart offset +1: keep the low level set by the host
.wrap_target
    nop side 0 [1]          ; low from restart offsets 2, 6, 10, ...
    nop side 1 [1]          ; rising edge at offsets 4, 8, 12, ...
.wrap
