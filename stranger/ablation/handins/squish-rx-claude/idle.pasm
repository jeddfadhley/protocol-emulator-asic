; squish-rx, engine 2: has the wire been still for 250 samples? (JMP_PIN = DATA)
; Once per stillness, 260-310 samples after the last flip, it sets flag 2 (IDLE,
; for engine 1) and flag 3 (LONG, for engine 0). A flip that comes earlier
; starts the count again; engine 0 measures those exactly itself.
; The last pin poll comes right before the flags, so both are visible at the
; latest four ticks after engine 0 sees the next flip, and it looks after five:
; for every flip either both engines call it late or neither does.
.program squish_idle
    wait any edge 0         ; silent until the first flip
    jmp pin, high
low:
    set x, 25
low1:
    nop [7]
    jmp pin, high
    jmp x--, low1           ; 26 x 10 ticks
    set flag, 2
    set flag, 3
    wait 1 pin 0
high:
    set x, 25
high1:
    nop [7]
    skip pin
    jmp low
    jmp x--, high1          ; 26 x 11 ticks
    set flag, 2
    set flag, 3
    wait 0 pin 0
    jmp low
