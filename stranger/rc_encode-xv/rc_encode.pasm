.program rc_encode
; Engine 0, IN_BASE = 8 (ui_in[0]), 20 us/tick, shift right, autopush at 16.
.wrap_target
    set x, 23
bitloop:
    wait 1 pin 0 [31]   ; sample 32 ticks after seeing the rise
    in pins, 1          ; short high has ended, long high is still present
    wait 0 pin 0        ; don't accept the rest of a long high as a new bit
    jmp x--, bitloop

    wait 1 pin 0        ; trailing sync, never part of the payload
    wait 0 pin 0
    in null, 8          ; push C16..C19 and D0..D3 in the low byte
.wrap
