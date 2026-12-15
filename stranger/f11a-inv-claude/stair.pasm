; f11a staircase checker, engine 2, CLKDIV 0. Runs beside rx.pasm (engine 0).
;
; Config (handin.py): IN_BASE = 8. MAC_CTRL: OWNER = 2, EN = 1, CFG = 0.
;
; For every message it times the staircase exactly like engine 0 (n1..n4,
; S = n1 + n2 + n3 + n4) and checks, with the MAC's 40-bit accumulator,
; the spec's integer rules:  600 <= S <= 2700  and, for each run,
;     64 n - (4k-1) S >= 0   and   64 n - (4k+1) S - 1 < 0
; (that is |64 n - 4 k S| <= S) with k = 8, 4, 2, 2.
; All good: set flag 2 ("staircase OK"), which engine 0 requires at the
; end pulse. Then wait for flag 1 (engine 0: message done) and start over.
; Anything bad: halt (skip cancels `wait 1 flag 7` unless bad); engine 0 then reports the error at the end pulse.
;
; After edge 5: Y = n1, ISR = n2, H (CRC_X) = n3, OSR = n4, V (CRC) = S.

.program f11a_stair

top:
    wait 1 pin 0                ; edge 1, tick T
    nop                         ; T+1
    mov osr, ~time              ; T+2
    wait 0 pin 0                ; edge 2
    mov x, osr
    mov osr, ~time
    mov x, x + time             ; n1
    mov y, x
    wait 1 pin 0                ; edge 3
    mov x, osr
    mov osr, ~time
    mov x, x + time             ; n2
    mov isr, x
    wait 0 pin 0                ; edge 4
    mov x, osr
    mov osr, ~time
    mov x, x + time             ; n3
    mov crc, x
    wait 1 pin 0                ; edge 5
    mov x, osr
    mov osr, ~time
    mov x, x + time             ; n4
    mov osr, x
    mov x, x + y
    mov x, x + isr
    mov x, x + crc              ; S
    mov crc, crc swap           ; H = n3
    mov crc, x                  ; V = S

    ; ---- S >= 600: S - 24*25 >= 0 ----
    set x, 1
    mput mac.bias, x            ; ACC = 0
    mov x, crc
    mput mac.mula, x
    set x, 1
    mput mac.macc, x            ; ACC = S
    set x, 24
    mput mac.mula, x
    mov x, ~x                   ; -25
    mput mac.macc, x            ; ACC = S - 600
    mget x, mac.acc2
    skip !xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)
    ; ---- S <= 2700: 108*25 - S >= 0 ----
    set x, 1
    mput mac.bias, x            ; ACC = 0
    set x, 27
    mov x, x + x
    mov x, x + x                ; 108
    mput mac.mula, x
    set x, 25
    mput mac.macc, x            ; ACC = 2700
    mov x, crc
    mput mac.mula, x            ; A = S
    mov x, ~null                ; -1
    mput mac.macc, x            ; ACC = 2700 - S
    mget x, mac.acc2
    skip !xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)

    ; ---- run 1 (n1 in Y), k = 8 ----
    set x, 1
    mput mac.bias, x
    mput mac.mula, y            ; A = n1
    set x, 16
    mov x, x + x
    mov x, x + x                ; 64
    mput mac.macc, x            ; ACC = 64 n1
    mov x, crc
    mput mac.mula, x            ; A = S
    set x, 30
    mov x, ~x                   ; -31
    mput mac.macc, x            ; ACC = 64 n1 - 31 S
    mget x, mac.acc2
    skip !xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)
    set x, 1
    mov x, ~x                   ; -2
    mput mac.macc, x            ; ACC = 64 n1 - 33 S
    set x, 1
    mput mac.mula, x            ; A = 1
    mov x, ~null
    mput mac.macc, x            ; ACC = 64 n1 - 33 S - 1
    mget x, mac.acc2
    skip xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)

    ; ---- run 2 (n2 in ISR), k = 4 ----
    set x, 1
    mput mac.bias, x
    mput mac.mula, isr          ; A = n2
    set x, 16
    mov x, x + x
    mov x, x + x
    mput mac.macc, x            ; ACC = 64 n2
    mov x, crc
    mput mac.mula, x
    set x, 14
    mov x, ~x                   ; -15
    mput mac.macc, x            ; ACC = 64 n2 - 15 S
    mget x, mac.acc2
    skip !xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)
    set x, 1
    mov x, ~x
    mput mac.macc, x            ; ACC = 64 n2 - 17 S
    set x, 1
    mput mac.mula, x
    mov x, ~null
    mput mac.macc, x            ; - 1
    mget x, mac.acc2
    skip xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)

    ; ---- run 3 (n3 in H), k = 2 ----
    mov crc, crc swap
    mov y, crc                  ; Y = n3 (n1 is done)
    mov crc, crc swap           ; V = S again
    set x, 1
    mput mac.bias, x
    mput mac.mula, y
    set x, 16
    mov x, x + x
    mov x, x + x
    mput mac.macc, x            ; ACC = 64 n3
    mov x, crc
    mput mac.mula, x
    set x, 6
    mov x, ~x                   ; -7
    mput mac.macc, x            ; ACC = 64 n3 - 7 S
    mget x, mac.acc2
    skip !xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)
    set x, 1
    mov x, ~x
    mput mac.macc, x            ; ACC = 64 n3 - 9 S
    set x, 1
    mput mac.mula, x
    mov x, ~null
    mput mac.macc, x
    mget x, mac.acc2
    skip xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)

    ; ---- run 4 (n4 in OSR), k = 2 ----
    mov y, osr
    set x, 1
    mput mac.bias, x
    mput mac.mula, y
    set x, 16
    mov x, x + x
    mov x, x + x
    mput mac.macc, x            ; ACC = 64 n4
    mov x, crc
    mput mac.mula, x
    set x, 6
    mov x, ~x
    mput mac.macc, x            ; ACC = 64 n4 - 7 S
    mget x, mac.acc2
    skip !xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)
    set x, 1
    mov x, ~x
    mput mac.macc, x            ; ACC = 64 n4 - 9 S
    set x, 1
    mput mac.mula, x
    mov x, ~null
    mput mac.macc, x
    mget x, mac.acc2
    skip xneg
    wait 1 flag 7               ; bad: halt (flag 7 is never set)

    set flag, 2                 ; staircase OK
    wait 1 flag 1               ; engine 0: end of message; wrap to top
