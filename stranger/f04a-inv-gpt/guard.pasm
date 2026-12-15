; Engine 2. Cover the other engine's edge-processing interval.
; With TIMEOUT=0 a mismatch traps on the very sample it occurs.
; Count the detecting WAIT as sample 1, then require 42 more.
.program guard
.trap glitch
.wrap_target
watch:
    wait 1 pin 0
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout        ; sample 10
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout        ; sample 20
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout        ; sample 30
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout        ; sample 40
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout
    wait 1 pin 0 timeout        ; sample 43
    wait 0 pin 0
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout        ; sample 10
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout        ; sample 20
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout        ; sample 30
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout        ; sample 40
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout
    wait 0 pin 0 timeout        ; sample 43
.wrap
glitch:
    set flag, 7
    set flag, 6
    wait 0 flag 6               ; resume after the decoder sees idle
    ljmp watch
