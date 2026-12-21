; Measure flip intervals in samples. All paths return to the timed WAIT
; at the same offset, so its trap is also locked to the previous flip.
.program symbols
.trap close
.define DATA 0
.define BIT_READY 1
.define END_MSG 2
.define FIXED 3
.define STOP 5
.define ERROR 7

; Store 3 - 40 in ISR and 3 - 80 in the spare half of CRC.
    set x, 18
    mov x, x + x
    mov isr, ~x
    set x, 19
    mov x, x + x
    mov x, x + x
    mov crc, ~x
    mov crc, crc swap
    wait any edge 0
    jmp start

; No edge through +242. A pending reference or snap cannot end a frame.
close:
    skip !flag FIXED            ; 243
    jmp invalid
    set flag, END_MSG           ; 245
    skip !flag STOP             ; 246, capture must still be live
    jmp invalid
    jmp !y, was_low
    jmp pin, await_low          ; 249
invalid:
    set flag, ERROR
    jmp invalid
await_low:
    wait 0 pin 0                ; 250 and later
    jmp start
was_low:
    jmp pin, invalid            ; 249
    wait 1 pin 0                ; 250 and later
    jmp start

start:
    mov crc, ~time              ; +2 from first flip
    set flag, FIXED             ; reference required
    set y, 28
    mov y, y + y
    mov y, ~y                   ; 3 - 60
    mov osr, y                  ; +7
    ljmp arm [20]

; A reference or snap is always 60 samples, irrespective of the last length.
fixed:
    set y, 28                   ; +7
    mov y, y + y
    mov y, ~y
    mov osr, y
    mov x, x + y                ; spacing - 59
    set y, 3
    skip x<y
    jmp invalid
    clr flag, FIXED
    ljmp arm [12]               ; +16 and +17

; X = ~(previous flip time + 2). OSR = 3 - nominal samples.
; Timings in this loop count from the most recent flip.
.wrap_target
    wait any edge 0 timeout     ; +34, then stalled until next flip
    mov x, x + time             ; +1, X = spacing - 2 (mod 65536)
    mov crc, ~time              ; +2
    mov y, osr [1]
    skip !flag FIXED            ; +5
    jmp fixed
    mov x, x + y                ; +7, X = spacing - previous nominal + 1
    skip !xneg
    jmp shorter
    set y, 4                    ; +10
    mov y, ~y                   ; -5
    set flag, DATA
    jmp adjust
shorter:
    set y, 5                    ; +10
    clr flag, DATA
    nop [1]
adjust:
    mov x, x + y                ; +14, X = spacing - new nominal + 1
    mov y, y + osr
    mov osr, y
    set y, 3
    skip x<y                    ; only 0,1,2 are valid
    jmp bad
    set flag, BIT_READY         ; +20
    mov y, osr
    mov x, isr
    skip x!=y
    set flag, FIXED             ; length 8
    mov crc, crc swap
    mov x, crc
    mov crc, crc swap
    skip x!=y
    set flag, FIXED             ; +29, length 16
arm:
    set y, 0                    ; +30, remember the level for the trap
    skip !pin
    set y, 1
    mov x, crc                  ; +33
.wrap

bad:
    set flag, ERROR
    jmp bad
