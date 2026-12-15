; Engine 1, five clocks per tick, ten ticks per T.
; BIT is read before clearing READY. After DONE it reads as zero,
; so a partial codeword finishes with one pad bit. Test DONE only
; at a codeword boundary.
.program line
.define BIT 0
.define READY 1
.define DONE 2

.wrap_target
idle:
    skip flag READY
    jmp idle
    set pins, 1 [24]     ; SYNC
    nop         [24]
    set pins, 0 [9]

; Tick offsets below start at the rising edge of each symbol.
symbol:
    set pins, 1          ; 0
    skip flag BIT        ; 1
    jmp prefix_0         ; 2
    clr flag, READY [3]  ; 3, prefix 1
    skip flag BIT        ; 7
    jmp code_10          ; 8
    clr flag, READY [3]  ; 9, prefix 11
    skip flag BIT        ; 13
    jmp code_110         ; 14
    clr flag, READY [10] ; 15, prefix 111
last_bit:
    skip flag BIT        ; 6 or 26, after prefix 0 or 111
    jmp last_zero
    clr flag, READY [1]  ; 8 or 28, code 01 or 1111
long_low:
    set pins, 0 [9]      ; first T of a 2T low
short_low:
    set pins, 0 [7]      ; final T of every low
    skip flag DONE
    jmp symbol

    set pins, 1 [19]     ; END, 40 ticks
    clr flag, DONE [19]  ; producer may prepare the next frame
    set pins, 0 [16]     ; gap including idle check = 17+1+19*20+2
    set x, 18
gap:
    jmp x--, gap [19]
.wrap

prefix_0:
    clr flag, READY [1]  ; 3
    jmp last_bit         ; 5
last_zero:
    clr flag, READY      ; 8 or 28, code 00 or 1110
    jmp short_low
code_10:
    clr flag, READY [9]  ; 9
    jmp short_low        ; 19
code_110:
    clr flag, READY [3]  ; 15
    jmp long_low         ; 19
