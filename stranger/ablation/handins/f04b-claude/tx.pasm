; TURNSTILE (f04b) sender, engine 0, CLKDIV 0.
; Host words per message: len, addr, then one word per data byte (values only).
;
; Pins 0-3 hold the ring A, B, ~A, ~B (idle 0b0011, bit 0 = A).
;   F step: A' = ~B, B' = A : the ring rotated left by 1 (= right by 3)
;   R step: A' = B, B' = ~A : the ring rotated right by 1
; Pins 2, 3 are only this program's state; the spec uses pins 0 and 1.
; Two copies of the ring in the ISR, shifted down, give the rotation; the new
; value is written right after flag 0 (engine 1's 50-clock tick). Every path
; from one write to the next wait is shorter than 50 ticks.
;
; X = check, Y = data bytes left, OSR = byte being sent (8 bits, LSB first)
; flag 1 / flag 2 = at least 1 / 2 zeros in a row; flag 3 = check byte loaded
; Config: in_right, out_right, pull_thresh 8, out_base 0, out_count 4, in_base 0
.program turnstile_tx
start:
    pull                    ; word 0: idle here. len
    mov y, osr
    set x, 31               ; gap: 32 ticks (the first may be stale) + 1 below
gap:
    wait 1 flag 0
    jmp x--, gap
    set x, 3                ; opening turn F F F F
open:
    in pins, 4
    in pins, 4
    in null, 11
    wait 1 flag 0
    mov pins, isr   [4]     ; the delay covers the input synchronizer
    jmp x--, open
    pull                    ; addr
    in y, 4                 ; H = addr x 16 + len
    in osr, 4
    in null, 8
    mov x, isr              ; check after H: rotl(0) + H
    mov osr, isr
    ljmp more
; padding to the start of page 1 (44 words, never executed)
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ---- page 1: out pc, 1 dispatches on the data bit to word 0 or 1 ----
bit0:
    jmp zero
one:                        ; F step (data 1 or stuffed 1); ends the zero run
    in pins, 4
    in pins, 4
    in null, 11
    wait 1 flag 0
    mov pins, isr   [4]
    clr flag, 1
    clr flag, 2
next:
    jmp !osre, more
    skip !flag 3            ; byte finished: was it the check byte?
    jmp close
    jmp !y, check
    jmp y--, data           ; Y != 0: always jumps
data:
    pull
    in x, 8                 ; c = rotl8(c) + byte; bits 8-15 of X are junk
    in x, 8                 ; that nothing uses (in x, 8; 8 bits sent)
    in null, 7
    mov x, isr
    mov x, x + osr
    jmp more
check:
    set flag, 3
    mov osr, x
more:
    out pc, 1

zero:                       ; R step
    in pins, 4
    in pins, 4
    in null, 9
    wait 1 flag 0
    mov pins, isr   [4]
    skip !flag 2
    jmp one                 ; third zero in a row: stuff an F
    skip !flag 1
    set flag, 2             ; second zero
    set flag, 1
    jmp next

close:                      ; closing turn R R R R
    clr flag, 1
    clr flag, 2
    clr flag, 3
    set x, 3
closing:
    in pins, 4
    in pins, 4
    in null, 9
    wait 1 flag 0
    mov pins, isr   [4]
    jmp x--, closing
    set y, 3
park:                       ; F steps until (A, B) = (1, 1)
    in pins, 2
    in null, 14
    mov x, isr
    skip x!=y
    jmp done
    in pins, 4
    in pins, 4
    in null, 11
    wait 1 flag 0
    mov pins, isr   [4]
    jmp park
done:
    ljmp start
