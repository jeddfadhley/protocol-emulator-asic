.program can_metronome
; Engine 1 at CLKDIV 0: raise event flag 0 every 100 clocks (one CAN bit at
; 500 kbit/s and 50 MHz). The transmitter (engine 0) waits on the flag before
; every bit it drives, so every bit is exactly 100 clocks whatever path the
; transmitter's code took in between.
.wrap_target
    set flag, 0 [31]       ; 32 ticks
    nop         [31]       ; 32
    nop         [31]       ; 32
    nop         [3]        ; 4  -> 100
.wrap
