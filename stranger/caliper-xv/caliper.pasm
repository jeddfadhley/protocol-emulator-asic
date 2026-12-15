.program caliper
.trap frame

; Look for a continuous low interval longer than any gap inside a frame.
.wrap_target
idle:
    wait 0 gpio 8
    wait 1 gpio 8 timeout    ; 900 low ticks take the trap to frame
    jmp idle                 ; a pulse interrupted the interval

frame:
    set x, 23
bitloop:
    wait 1 gpio 8            ; first rise after idle or the previous fall
    in pins, 1               ; DATA at pin 9, shift right, autopush at 16
    wait 0 gpio 8
    jmp x--, bitloop
    in null, 8               ; pad bits 16..23 into the low byte of word 2
.wrap
