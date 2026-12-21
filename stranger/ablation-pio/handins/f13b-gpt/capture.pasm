.program capture
; CLK on GPIO 8, DAT at IN_BASE 9. On first entry X=0.
; After capture X=11 while waiting for the next frame. Restart
; then enters the checker, with one pair of TX words per frame.
    jmp !x, frame
verify:
    pull                ; final X = 11 - edge_count/2
    mov y, ~osr         ; expected to equal 8 * the header nibble
    pull                ; corrected header in bits 14..11
    out x, 8
    jmp x!=y, bad
    jmp verify

.wrap_target
frame:
    set x, 11
    set y, 1
    mov isr, y          ; length marker, count zero
    wait 1 gpio 8
rise:
    in pins, 1
    jmp x--, fall       ; count each pair, including the header
fall:
    wait 0 gpio 8
    in pins, 1 [23]     ; fall + 1. Autopush on every eighth bit.
    mov y, isr          ; +25. Only zero right after an autopush.
    jmp !y, reset
    jmp ready [1]
reset:
    set y, 1
    mov isr, y
ready:
    set y, 12 [7]       ; +29
    jmp pin, bad        ; +37
again:
    jmp pin, rise       ; +38,40,...,62
    jmp y--, again
    ; No rise yet. Probe the rest of the gap more often than
    ; the minimum CLK high time, including the last illegal sample.
    jmp pin, bad [31]   ; +64
    jmp pin, bad [31]   ; +96
    jmp pin, bad [20]   ; +128
    jmp pin, bad        ; +149
    mov isr, x
    push                ; valid counts are 0xff87..0xffff
.wrap
bad:
    set flag, 4
    jmp bad
