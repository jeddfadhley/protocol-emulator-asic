.program edges
; Flags shared with readings:
;   0 sample the new level (middle of a Manchester bit)
;   1 expect stop at next midpoint, 2 stop completed
;   3 next edge must be a midpoint (run began on a bit boundary)
;   4 idle or checking final gap, 6 permanent fault, 7 capture ended
; CRC halves hold the single-half thresholds 92 and 105.
.trap idle
idle:
    wait 1 pin 0
    skip flag 4
    jmp fault
    mov x, ~time
    clr flag, 4
    clr flag, 3
    wait 0 pin 0 timeout
    mov x, x + time
    mov osr, ~time
    ; Here the first timestamp was at +3, so X = high length - 3.
    set y, 9
    mov isr, y
    in null, 5
    mov y, isr
    jmp y--, first_min
first_min:
    skip x>=y
    jmp fault
    set y, 20
    mov y, y + isr
    skip x<y
    jmp fault

    ; Preamble low acts like a second half. From here, every run
    ; starts at a boundary or midpoint and ends at one of the two.
listen:
    mov x, osr
    wait any edge 0 timeout
    mov x, x + time
    mov osr, ~time
    ; X = run length - 2. A single half toggles boundary/midpoint.
    mov y, crc
    skip x>=y
    jmp fault
    mov crc, crc swap
    mov y, crc
    mov crc, crc swap
    skip x>=y
    jmp single

    ; Two halves must cross a boundary, never a midpoint.
    skip !flag 3
    jmp fault
    set y, 23
    mov isr, y
    set y, 6
    in y, 3
    mov y, isr
    skip x>=y
    jmp fault
    set y, 17
    mov y, y + isr
    skip x<y
    jmp fault
    jmp midpoint
single:
    skip !flag 3
    jmp midpoint
    set flag, 3
    jmp listen
midpoint:
    clr flag, 3
    skip !flag 1
    jmp stop
    set flag, 0
    jmp listen
fault:
    set flag, 6
    jmp fault
stop:
    ; Stop must be low then high. Its rising edge was the midpoint.
    skip pin
    jmp fault
    clr flag, 1
    mov x, osr
    wait 0 pin 0 timeout
    mov x, x + time
    ljmp finish
finish:
    mov y, crc
    skip x>=y
    jmp bad_stop
    mov crc, crc swap
    mov y, crc
    mov crc, crc swap
    skip x<y
    jmp bad_stop
    set flag, 2
    set flag, 4
    wake flag 7
    wait 1 pin 0 timeout
bad_stop:
    set flag, 6
    jmp bad_stop
