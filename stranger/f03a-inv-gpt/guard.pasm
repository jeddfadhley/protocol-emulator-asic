; Engine 2 never misses a sample during the other engine's arithmetic.
; TIMEOUT=0 makes each guarded WAIT a one-clock assertion.
.program guard
.trap glitch
.wrap_target
    wait 1 pin 0
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout

    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout

    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout

    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 0 pin 0
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout

    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout

    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout

    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
.wrap
glitch:
    set flag, 7
    jmp glitch
