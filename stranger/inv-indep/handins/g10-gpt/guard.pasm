.program guard
.trap bad
; Engine 2. Test the pin on every tick capture spends timestamping.
; Any one-clock run is fatal. Bound low runs well before TIME wraps.
    jmp pin, first
bad:
    set flag, 0
halt:
    jmp halt
first:
    wait 0 pin 0
    jmp pin, bad
    wait 1 pin 0 timeout
    jmp pin, first
    jmp bad
