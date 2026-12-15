.program guard
; Engine 2. Watch every clock, including the timing engine's
; arithmetic after an edge. Every legal run lasts at least 16
; clocks. The initial idle may be arbitrarily short.
    jmp pin, idle
bad:
    set flag, 7
halt:
    jmp halt
idle:
    wait 0 pin 0
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    wait 1 pin 0
    jmp pin, h2
    jmp bad
h2: jmp pin, h3
    jmp bad
h3: jmp pin, h4
    jmp bad
h4: jmp pin, h5
    jmp bad
h5: jmp pin, h6
    jmp bad
h6: jmp pin, h7
    jmp bad
h7: jmp pin, h8
    jmp bad
h8: jmp pin, h9
    jmp bad
h9: jmp pin, h10
    jmp bad
h10: jmp pin, h11
    jmp bad
h11: jmp pin, h12
    jmp bad
h12: jmp pin, h13
    jmp bad
h13: jmp pin, h14
    jmp bad
h14: jmp pin, h15
    jmp bad
h15: jmp pin, idle
    jmp bad
