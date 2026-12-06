.program replay_ir
; Plays back an infrared remote captured by `record` from an IR receiver
; module (TSOP382xx: low during a burst), and drives an IR LED with the
; 38 kHz carrier during every burst: a learning remote in 15 instructions.
; Written after the hardware was frozen (firmware only).
;
; One tick is half a carrier period: CLKDIV = 657 at 50 MHz (13.16 us,
; 38.0 kHz). Record at the same CLKDIV. Words alternate space, burst,
; space, ... (the receiver idles high). A space of I ticks is exact; a burst
; is I ticks of carrier, rounded down to a whole period (one tick at most,
; 13 us, far inside a receiver's tolerance). The carrier runs from the
; burst's first tick, so the receiver sees the burst start on time.
; Config: side_base = the LED pin, OUT_RIGHT; DMA (TX) from the packet RAM.
;
; Timing (v5 fetch pipeline, docs/isa.md 2.1a): run it at CLKDIV >= 1 (the
; carrier needs CLKDIV 657 anyway), where every jump takes 1 tick as in v4
; and the counts above are exact. At CLKDIV 0 each taken jump would take 2
; ticks: the carrier would be 3 ticks a period and the space 2I - 4.
.pipelined
.side_set 1
    set y, 3                side 0
    mov y, ~y               side 0  ; Y = -4: the loops' own cost
    pull                    side 0  ; word 0: the level after the first edge (unused: idle is no light)
.wrap_target
    pull                    side 0  ; 1  a space of I ticks
    mov x, osr              side 0  ; 2
    mov x, x + y            side 0  ; 3  X = I - 4
space:
    jmp x--, space          side 0  ;    I - 3 ticks
    pull                    side 1  ; 1  a burst of I ticks: the carrier starts
    out null, 1             side 0  ; 2  OSR = I / 2
    mov x, osr              side 1  ; 3
    mov x, x + y            side 0  ; 4  X = I/2 - 4
    nop                     side 1  ; 5
    nop                     side 0  ; 6
burst:
    nop                     side 1  ;    one carrier period per pass:
    jmp x--, burst          side 0  ;    2 x (I/2 - 3) ticks
.wrap
