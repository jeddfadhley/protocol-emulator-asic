.program guard
; Catch even one-sample reversals during the timing engine's arithmetic.
; Each edge must be followed by 70 more samples of the new level.
.trap armed
    jmp pin, fault
rising:
    wait 1 pin 0
    wait 0 pin 0 timeout
fault:
    set flag, 6
    jmp fault
armed:
    jmp pin, falling
    jmp rising
falling:
    wait 0 pin 0
    wait 1 pin 0 timeout
    jmp fault
