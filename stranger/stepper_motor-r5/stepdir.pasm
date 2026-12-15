; STEP/DIR indexer for a DRV8825-style driver.
; CLKDIV = 9: one tick = 10 clocks = 200 ns at 50 MHz.
; side-set pin (SIDE_BASE = 8) = STEP, set pin (SET_BASE = 9, SET_COUNT = 1) = DIR.
; One TX word per move: the move as a 16-bit two's-complement number.
; Each STEP pulse: 25 ticks high (5 us), 25 ticks low (5 us) -> 100 kHz.
.program stepdir
.side_set 1
.wrap_target
    pull block          side 0          ; wait for a move (STEP low while waiting)
    mov x, osr          side 0
    skip xneg           side 0          ; negative move: cancel the jump
    jmp pos             side 0
    mov x, ~x           side 0          ; X = |n| - 1
    set pins, 0         side 0 [3]      ; DIR low, then 4 ticks of setup
    jmp step            side 0
pos:
    jmp x--, dirhi      side 0          ; X = n - 1 (jumps or falls through to dirhi)
dirhi:
    set pins, 1         side 0 [4]      ; DIR high, then 5 ticks of setup
step:
    nop                 side 1 [15]     ; STEP rises: 16 ticks
    nop                 side 1 [8]      ; + 9 = 25 ticks high
    nop                 side 0 [15]     ; STEP falls: 16 ticks
    jmp x--, step       side 0 [8]      ; + 9 = 25 ticks low
.wrap
