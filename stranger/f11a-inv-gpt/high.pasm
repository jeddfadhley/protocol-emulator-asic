.program high_guard
; A legal run is at least ceil(7 * 600 / 64) = 66 samples.
; Watch all 65 samples after every rising edge, including the very next.
.trap long_enough
    jmp pin, error                  ; LINE must start low
.wrap_target
    wait 1 pin 0
    wait 0 pin 0 timeout
error:
    set flag, 0
    jmp error
long_enough:
    wait 0 pin 0
.wrap
