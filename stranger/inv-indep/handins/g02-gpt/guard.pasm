; Check every sample in the recorder's blind interval after each edge.
; TIMEOUT=0 makes a failed level test trap on its first evaluation.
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
.wrap
glitch:
    set flag, 7
halt:
    jmp halt
