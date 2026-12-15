; blink.pasm: the setup check. Not a protocol: it toggles one pin.
; With CLKDIV 0 one tick is one clock. Each half period is 1 + 7 = 8 ticks,
; so the pin (engine pin 8 = uo_out[0]) is high for 8 clocks, low for 8.
.wrap_target
    set pins, 1     [7]
    set pins, 0     [7]
.wrap
