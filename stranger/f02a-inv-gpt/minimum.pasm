; Engine 2. Check every sample, including the ones immediately
; following a transition. TIMEOUT=31 traps on the 32nd stalled tick.
.program minimum
.trap held
    jmp pin, bad              ; idle required at startup
.wrap_target
    wait 1 pin 0
    wait 0 pin 0 timeout      ; a fall at +1 through +32 is too early
bad:
    set flag, 7
    wait 0 flag 7
held:
    wait 0 pin 0              ; first evaluated at +33
.wrap
