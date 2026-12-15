.program carrier
; Engine 0. One tick = 8 clocks. Y = 1500 ticks after the timeout.
; Shared flags: 0 bit ready, 1 bit value, 2 inside frame.
.trap stopped
    wait 1 gpio 8           ; ignore initial low
start:
    set x, 31               ; already at the first rising edge
cycle:
    wait 0 gpio 8
    wait 1 gpio 8 timeout   ; 125 ticks without a rise means field stop
    jmp x--, cycle

    set flag, 1             ; 32 uninterrupted periods
publish:
    skip !flag 2            ; ignore steady carrier outside frames
    set flag, 0
    jmp start               ; the returning rise starts the next bit

stopped:
    mov x, ~time
    wait 1 gpio 8           ; also parks here after final power down
    mov x, x + time
    skip x<y
    jmp first_stop
    clr flag, 1             ; short stop finishes a zero
    jmp publish
first_stop:
    set flag, 2             ; next bit is the start bit
    jmp start
