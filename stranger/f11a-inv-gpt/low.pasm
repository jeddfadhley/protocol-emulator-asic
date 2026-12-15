.program low_guard
; As in high.pasm, but after falling edges. The receiver signals an
; end pulse with flag 1 during the first 65 clocks of the following low.
.trap long_enough
    wait 1 pin 0
.wrap_target
    wait 0 pin 0
    wait 1 pin 0 timeout
error:
    set flag, 0
    jmp error
long_enough:
    skip flag 1                     ; +66 from falling edge
    jmp normal
    clr flag, 1
    set x, 30
    nop [28]                        ; +70 .. +98
gap:
    jmp pin, error                  ; +99, +129, ..., +999
    jmp x--, gap [28]               ; shorter glitches caught by high_guard
normal:
    wait 1 pin 0                    ; even a rise at +1000 is still high
.wrap
