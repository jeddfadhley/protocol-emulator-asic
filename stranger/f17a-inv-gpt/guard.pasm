; Engine 2. Cover the first 38 clocks of EVERY run, including single
; clock glitches while the measuring engine is busy with arithmetic.
.program guard
.trap stable
    jmp pin, bad
    jmp rise
stable:
    ; Still at this level on clock 39, or engine 0 signals an error.
    jmp pin, fall
rise:
    wait 1 pin 0
    wait 0 pin 0 timeout
    jmp bad
fall:
    wait 0 pin 0
    wait 1 pin 0 timeout
bad:
    set flag, 4
    jmp bad
