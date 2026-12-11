; PDI_CLK engine (engine 1), CLKDIV 0: 1 MHz, 25 clocks low, 25 high.
; SIDE_BASE = 8 (PDI_CLK, uo_out[0]). Flag 0 marks each falling edge for the
; data engine. Runs free from the start, whatever the host does.
.side_set 1
.wrap_target
    set flag, 0  side 0 [15]   ; falling edge, 16 clocks
    nop          side 0 [8]    ; 9 -> 25 low
    nop          side 1 [15]   ; rising edge, 16
    nop          side 1 [8]    ; 9 -> 25 high
.wrap
