.program dcf77_mark
; Engine 0: the second marks on DATA (pin 8 = uo_out[0], SET_BASE 8, SET_COUNT 1).
; CLKDIV 0 at a 1 kHz chip clock: one tick = one clock = 1 ms.
; One pass is exactly 1000 ticks whenever the encoder (engine 1) has the next
; symbol ready (flag 0), which it always has between messages; it waits here,
; DATA low, only before the first and after the last symbol.
; Flags: 0 VALID (cleared by the wait), 1 MARK, 2 LONG (a 1 bit), 3 ACK (set here).
; Tick offsets below are from the tick that raises DATA (offset 0).
.wrap_target
top:
    wait 1 flag 0               ; -2: next symbol ready
    skip !flag 1                ; -1: no mark this second -> cancel the set
    set pins, 1         [1]     ; 0, 1: DATA high (reduced carrier)
    set x, 15                   ; 2
w1: jmp x--, w1         [5]     ; 3 .. 98 (16 x 6)
    skip flag 2                 ; 99: a 1 bit keeps DATA high
    set pins, 0                 ; 100: a 0 bit ends (0.1 s)
    set flag, 3                 ; 101: ACK, flags 1 and 2 have been read
    set x, 15           [1]     ; 102, 103
w2: jmp x--, w2         [5]     ; 104 .. 199 (16 x 6)
    set pins, 0                 ; 200: a 1 bit ends (0.2 s)
    set x, 31           [28]    ; 201 .. 229
w3: jmp x--, w3         [23]    ; 230 .. 997 (32 x 24); then -2 = 998
.wrap
