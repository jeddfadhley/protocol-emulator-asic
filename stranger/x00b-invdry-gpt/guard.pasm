; Engine 2 covers engine 0's arithmetic after each edge. A second
; transition in clocks 1..27 is always illegal. Timeout is success.
.program guard
.define BAD 6
.trap armed
    jmp pin, high               ; LINE must start idle
error:
    set flag, BAD
    jmp error

armed:
    jmp pin, high
low:
    wait 1 pin 0
    wait 0 pin 0 timeout
    jmp error
high:
    wait 0 pin 0
    wait 1 pin 0 timeout
    jmp error
