; Engine 2. Once an edge arrives, watch every one of the next 20 clocks.
; A transition there is always illegal. At +21 the trap selects the next
; polarity. Engine 0 is already waiting by +15.
.program guard
.define GLITCH 5
.trap rearm

    jmp pin, low_next       ; must start high
bad:
    set flag, GLITCH
stop:
    jmp stop

rearm:
    jmp !x, high_next
low_next:
    set x, 0
    wait 0 gpio 8
    wait 1 gpio 8 timeout   ; success before the trap means too short
    jmp bad
high_next:
    set x, 1
    wait 1 gpio 8
    wait 0 gpio 8 timeout
    jmp bad
