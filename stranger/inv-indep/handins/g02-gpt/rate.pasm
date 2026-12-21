.program rate
.define LONG 4
.define TIMING 5
.define DONE 6
.define ERROR 7
.define GAP 1
.define LO_N 16
.define LO_D 17
.define HI_N 18
.define HI_D 19
.trap saturate
; Independent watchdog keeps the recorder's rise wait continuous
; even during arbitrarily long idle. Its flag lasts until the fall.
watch:
    wake flag TIMING
    wait 1 pin 0 timeout
    jmp pin, rising
    jmp init
saturate:
    set flag, LONG
    wake flag TIMING
    wait 1 pin 0
    jmp pin, rising
    jmp init
rising:
    wait 0 pin 0
    clr flag, LONG
    jmp watch

init:
    ; Work in ticks/half = 100*r. Keep the two rational bounds
    ; in packet RAM, starting with 98/1 .. 102/1.
    set x, LO_N
    mput mac.pw, x
    set x, 24
    mov isr, x
    set x, 2
    in x, 2
    mput mac.wr, isr
    set y, 1
    mput mac.wr, y
    set x, 4
    mov x, x + isr
    mput mac.wr, x
    mput mac.wr, y
    set x, 16
    mov x, x + x
    mov crc, x
    clr flag, GAP
    ljmp outer
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
; @page
; One outer iteration per possible left endpoint. CRC_X holds
; its successor and CRC walks all right endpoints up to the gap.
outer:
    mov x, crc
    set y, 1
    mov x, x + y
    mov crc, crc swap
    mov crc, x
    mov crc, crc swap
    mov osr, null           ; h = sum of half counts
    mov isr, null           ; d = sum of durations
inner:
    mov x, crc
    mput mac.rd, x
    set y, 1
    mov x, x + y
    mov crc, x
    mov y, osr
    mget osr, mac.rdq
    out x, 4
    jmp !x, at_gap
    mov y, y + x
    out x, 12
    mov osr, y
    mov x, x + isr
    mov isr, x
    ljmp lower
at_gap:
    out x, 12
    jmp !x, end
    ; Only apply the idle constraint when the left endpoint
    ; itself is the final fall.
    jmp !y, idle
advance:
    clr flag, GAP
    mov crc, crc swap
    jmp outer
idle:
    set flag, GAP
    mov isr, x
    set y, 20
    mov osr, y
    ljmp upper
end:
    ljmp compare
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
; @page
; If (d - 4)*LO_D - h*LO_N >= 0, replace the lower bound.
; Signed products and sums fit easily in 32 bits. ACC1=X[31:16].
lower:
    set x, LO_D
    mput mac.rd, x
    set y, 3
    mov y, ~y
    mov y, y + isr
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.mul, x
    set x, LO_N
    mput mac.rd, x
    mov y, osr
    jmp y--, neg_lo
neg_lo:
    mov y, ~y
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.macc, x
    mget x, mac.acc1
    skip !xneg
    jmp upper
    set x, LO_N
    mput mac.pw, x
    set y, 3
    mov y, ~y
    mov y, y + isr
    mput mac.wr, y
    mov y, osr
    mput mac.wr, y
; If (d + 4)*HI_D - h*HI_N < 0, replace the upper bound.
upper:
    set x, HI_D
    mput mac.rd, x
    set y, 4
    mov y, y + isr
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.mul, x
    set x, HI_N
    mput mac.rd, x
    mov y, osr
    jmp y--, neg_hi
neg_hi:
    mov y, ~y
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.macc, x
    mget x, mac.acc1
    skip xneg
    jmp again
    set x, HI_N
    mput mac.pw, x
    set y, 4
    mov y, y + isr
    mput mac.wr, y
    mov y, osr
    mput mac.wr, y
again:
    skip !flag GAP
    jmp next
    ljmp inner
next:
    ljmp advance
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
    nop  ; pad
; @page
; HI_N * LO_D - HI_D * LO_N has to be nonnegative.
compare:
    set x, HI_N
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.mula, x
    set x, LO_D
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.mul, x
    set x, HI_D
    mput mac.rd, x
    mget y, mac.rdq
    jmp y--, negate
negate:
    mov y, ~y
    mput mac.mula, y
    set x, LO_N
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.macc, x
    mget x, mac.acc1
    skip !xneg
    set flag, ERROR
    set flag, DONE
park:
    jmp park
