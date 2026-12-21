; TURNSTILE step clock (engine 1, CLKDIV 0): event flag 0 every 50 clocks = 1 us.
.program tick
.wrap_target
    set flag, 0   [31]      ; 32
    nop           [17]      ; + 18 = 50 clocks
.wrap
