.program capture
.trap trailing
; Engine 0. DMA stores TIME one tick after each transition.
; The first high can have arbitrary length.
    wait 0 pin 0
.wrap_target
    in time, 16
    wait 1 pin 0
    in time, 16
    wait 0 pin 0 timeout
.wrap

; Only a final high can be this long. The guard also covers a
; one-sample low exactly on the tick of SET.
trailing:
    set flag, 1
    wait 0 pin 0
    set flag, 0
halt:
    jmp halt
