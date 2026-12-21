.program frame
.side_set 1
; GPIO 0..4 from the timer. GPIO 5 is high from edge+1 to edge+27.
; GPIO 6 carries serial data and GPIO 7 qualifies it for the CRC engine.
; At startup and after a tail DATA must be low. Keep the post-frame
; state until the timer accepts idle and the next opening flag.
tail:
    jmp pin, bad        side 0
    jmp closed          side 0
; The low four bus bits are code addresses. Y tracks context.
long_run:                          ; 2
    jmp y--, close      side 0
    jmp route           side 0      ; underflow marks a pending 4U
short_run:                         ; 4
    jmp !y, emit        side 0
    jmp y--, special    side 0
skip_run:                          ; 6 (idle or opening)
    set pins, 4         side 0
    set y, 0            side 0
    jmp route           side 0
medium:                            ; 9, 10
    jmp !y, emit        side 0
    jmp !y, emit        side 0
bad:                               ; 11
    set flag, 6         side 0
close:
    push                side 0      ; flush partial word, or an empty word
    set pins, 2         side 0      ; serial 1 without qualifier means end
    set flag, 0         side 0
closed:
    set y, 1            side 0      ; allow a short tail
    jmp route           side 0
special:
    jmp !y, tail        side 0      ; tail
    set y, 0            side 0
    set x, 3            side 0      ; 4U + stuff -> 11
    mov osr, x          side 0
emit:
    out pins, 1         side 0      ; extra bus bit copies the MSB
    set flag, 0         side 0
    in x, 2             side 0 [1]  ; assemble the actual bytes here
    mov pins, x         side 0
    set flag, 0         side 0
route:
    jmp pin, falling    side 0
    wait 1 gpio 8       side 0
.wrap_target
    mov osr, pins       side 1 [15]
    mov x, osr          side 1 [10]
    out pc, 4           side 0
falling:
    wait 0 gpio 8       side 0
.wrap
