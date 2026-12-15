; USB low-speed bit clock (engine 1, CLKDIV 0, 50 MHz).
; Raises event flag 0 once per bit cell: periods 33, 33, 34 clocks,
; i.e. 100 clocks per 3 bits = exactly 1.5 Mb/s on average.
; Engine 0 waits on the flag (wait 1 flag 0 clears it) at every cell.
.program usb_bitclock
.wrap_target
    set flag, 0  [31]      ; 32 ticks
    nop                    ; 1  -> 33
    set flag, 0  [31]
    nop                    ; 33
    set flag, 0  [31]
    nop          [1]       ; 2  -> 34
.wrap
