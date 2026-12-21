.program timer
; Drive a code during each legal interval. The sampler reads at edge+1
; through two synchronizer flops, so write code n at offset n-2.
.wrap_target
idle:
    set pins, 6
    wait 1 gpio 5
    set flag, 5          ; frame in progress until a low idle after close
    set y, 1
opening:
    wait 0 gpio 5
    set pins, 11 [2]
    set x, 4 [9]
open_delay:
    jmp x--, open_delay [27]
    set pins, 6 [26]
    set pins, 11
    wait 1 gpio 5
    jmp y--, opening
; The strobe falls at +28, visible at +31. Its rising edge
; appears four clocks after each DATA transition.
sync:
    wait 0 gpio 5 [9]
    set pins, 4 [14]      ; +41
    set pins, 11 [4]
    jmp pin, sync         ; +61
    set x, 12 [26]
    set pins, 9 [18]      ; +89
    set pins, 11 [4]
    jmp pin, sync         ; +113
    nop [22]
    set pins, 26 [22]     ; +137, also supply the MSB on GPIO 4
    set pins, 11 [4]
    jmp pin, sync         ; +165
    nop [18]
    set pins, 2 [26]      ; +185
    set pins, 11 [4]
    jmp pin, sync         ; +217
    wait 0 gpio 7        ; parser has closed the frame
    wait 0 gpio 8        ; idle must be low
    clr flag, 5
idle_delay:
    jmp x--, idle_delay [28]
.wrap
