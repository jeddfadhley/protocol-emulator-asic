; Pulse-counter driver: CP on pin 8 (side bit 0), /MR on pin 9 (side bit 1).
; CLKDIV 0: one tick = one clock = 20 ns.
; Per message (one TX word = N, 1..65535):
;   /MR low 2 clocks (clear), /MR high 2 clocks before the first CP rise (t_rec),
;   then N pulses, each CP high 2 clocks, CP low 2 clocks.
.program counter
.side_set 2
.wrap_target
    pull block      side 0b10       ; idle: /MR high, CP low (driven every stalled tick)
    out x, 16       side 0b00 [1]   ; clear: /MR low for 2 clocks
    jmp x--, loop   side 0b10 [1]   ; /MR high, 2 clocks of recovery; X = N-1
loop:
    nop             side 0b11 [1]   ; CP high 2 clocks (rising edge = count)
    jmp x--, loop   side 0b10 [1]   ; CP low 2 clocks; N passes in all
.wrap
