; Engine 0. TIME at +1 after an edge finishes the previous measurement.
; Its complement at +2 starts the next. Thus X = width - 2, even on wrap.
; ISR holds -40, CRC holds -178 (constant registers loaded at setup).
.program runs
.trap gap
    mov isr, x
    jmp idle

; The last stalled evaluation is at +395. Flag 4 means the run was
; high, which can never end a frame. Engine 2 rejects short glitches,
; so a rise at +396..399 must still be high on the final check.
gap:
    skip !flag 4            ; +396
    jmp bad
    set flag, 5              ; +398 notify the byte engine
    jmp pin, bad            ; +399 last low sample required
idle:
    wait 1 pin 0            ; ready even for a gap of exactly 400
    set flag, 4
    mov x, ~time
    wait 0 pin 0 timeout
    mov x, x + time
    mov osr, ~time
    mov x, x + crc          ; START width - 180
    set y, 21
    mov y, y + y
    jmp y--, check_start    ; Y = 41
check_start:
    skip x<y
    jmp bad
    clr flag, 4
    set flag, 3              ; start of frame
    jmp arm [17]            ; +11 through +28

arm:
    mov x, osr              ; +29
    wait any edge 0 timeout ; +30 .. +395
    mov x, x + time         ; +1
    mov osr, ~time          ; +2
    skip !pin
    set flag, 4
    skip pin
    clr flag, 4
    clr flag, 0
    clr flag, 1
    mov x, x + isr          ; +9  X = n - 42
    set y, 17
    skip x>=y
    jmp zero                ; 42..58
    set y, 27
    mov y, ~y
    mov x, x + y            ; +15 X = n - 70
    set y, 21
    skip x>=y
    jmp one                 ; 70..90
    set y, 27
    mov y, ~y
    mov x, x + y            ; +21 X = n - 98
    set y, 25
    skip x<y
    jmp bad
    set flag, 1              ; 98..122
    jmp ready
one:
    set flag, 0
    jmp ready [6]
zero:
    jmp ready [13]
ready:
    set flag, 2              ; +27 valid trit, data flags already stable
    jmp arm
bad:
    set flag, 7
    jmp bad
