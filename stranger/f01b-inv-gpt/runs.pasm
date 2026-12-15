; Engine 0. One tick per sample. Send LONG, then strobe READY.
; Engine 1 raises NEED_GAP after SSL and waits for us to clear it.
.program runs
.define READY 0
.define LONG 1
.define NEED_GAP 2
.define ACTIVE 3
.define WIDTH_ERROR 4
.trap check_gap

    set x, 30
    mov isr, ~x             ; -31
    set x, 19
    mov crc, ~x             ; -20 (scratch register, CRC stepping disabled)
    set y, 15               ; both windows contain 15 widths
idle:
    wait 0 gpio 8           ; t = 0 at first falling edge
    set flag, ACTIVE
    mov osr, ~time [11]     ; +2 as on every subsequent edge
    mov x, osr              ; +14
.wrap_target
    wait any edge 0 timeout ; +15 through +154 inclusive (TIMEOUT = 139)

    ; The guard engine covers early edges while this program computes.
    ; At this edge+1, X = ~(previous edge+2) + (this edge+1) = n-2.
    mov x, x + time         ; +1
    mov osr, ~time          ; +2 next origin, even across TIME wrap
    mov x, x + isr          ; +3 n-33
    skip !flag NEED_GAP
    jmp bad                 ; +5 any edge here is too early for a gap
    clr flag, LONG
    skip x<y
    set flag, LONG          ; +8 try Long if outside the Short window
    skip !flag LONG
    mov x, x + crc          ; +10 n-53 if trying Long
    skip x<y
    jmp bad
    set flag, READY         ; +13
    mov x, osr              ; +14
.wrap
check_gap:
    ; No change through +154. Only END permits this.
    skip flag NEED_GAP      ; +155
    jmp bad
    clr flag, NEED_GAP      ; +157
    clr flag, ACTIVE        ; +158
    jmp pin, idle           ; +159 must still be high, +160 can fall
bad:
    set flag, WIDTH_ERROR
stop:
    jmp stop
