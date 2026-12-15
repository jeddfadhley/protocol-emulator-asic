; Engine 2. Watch for even a single-sample reversal while engine 0
; is between waits. After 34 stable samples the edge timer is already
; watching again and will reject any interval shorter than 42.
.program guard
.define ERROR 6
.trap stable

low:
    wait 1 pin 0
    wait 0 pin 0 timeout
    jmp failed
high:
    wait 0 pin 0
    wait 1 pin 0 timeout
failed:
    set flag, ERROR
    jmp failed
stable:
    jmp pin, high
    jmp low
