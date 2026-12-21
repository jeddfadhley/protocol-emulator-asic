; WEAVE-8 receiver, engine 0: collects the half-planes, counts the
; codewords (flag 4 = last of a half-plane), computes s1, assembles bytes.
; Parks: ACC[15:0] = n3 b, ACC[31:16] = n2 b, A = n1 b, X = n1 a, Y = n0 b,
; OSR = n0 a. ISR = K = 2^(16-N) while collecting, the output word afterwards.
; Pins: uio2-5 = N-1, in the p1 plane the current nibble n0 n1 n2 n3.
; RX FIFO: per frame N-1, then ceil(N/2) words of two bytes, first byte on top.
; Written by gen_pasm.py
.program collect
    set x, 3
    in x, 8
    in null, 8
    mput mac.cfg, isr        ; unsigned operands
start:
; header: 8 edges; Y = s1, X = n1, OSR = n0
    set y, 0
    set x, 0
    mov osr, null
    wait any edge 6
    skip !pin
    mov y, ~y               ; s1
    wait any edge 6
    wait any edge 6
    skip !pin
    mov x, ~null            ; n1
    skip !pin
    mov y, ~y               ; s1
    wait any edge 6
    skip !pin
    mov osr, ~null          ; n0
    skip !pin
    mov y, ~y               ; s1
    wait any edge 6
    wait any edge 6
    wait any edge 6
    skip !pin
    mov y, ~y               ; s1
    mov isr, x
    mov x, y
    clr flag, 1
    skip !xneg
    set flag, 1
    mov x, isr
    mov pins, osr
    set pins, 0
    skip !xneg
    set pins, 1
    skip flag 1
    jmp hok
    skip !flag 3
    jmp hs3
    skip !flag 2
    mov pins, ~osr          ; 011: flip n0
    jmp hok
hs3:
    skip !flag 2
    jmp hok
    skip !xneg              ; 101: flip n1
    set pins, 0
    skip xneg
    set pins, 1
hok:
    wait any edge 6
    mov isr, null
    in pins, 4
    push                    ; N-1 to the host
    set x, 1
    nop
    nop
    page 1
    mov pc, pins
    nop
    nop
    nop
    nop
    nop
    nop
; 16-N times: entered at word N-1 of the page
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov isr, x              ; K, also the count marker each X starts from
; n3 a
    mov x, isr
c0:
    wait any edge 6
    clr flag, 4
    skip !xneg
    set flag, 4
    mov x, x + x
    skip !pin
    mov x, x + isr
    skip flag 4
    jmp c0
; n3 b
    mov x, isr
c1:
    wait any edge 6
    clr flag, 4
    skip !xneg
    set flag, 4
    mov x, x + x
    skip !pin
    mov x, x + isr
    skip flag 4
    jmp c1
    set y, 1
    mput mac.mula, y
    mput mac.mul, x         ; ACC = n3 b
; n2 a
    mov x, isr
c2:
    wait any edge 6
    clr flag, 4
    skip !xneg
    set flag, 4
    mov x, x + x
    skip !pin
    mov x, x + isr
    skip flag 4
    jmp c2
    ljmp pg2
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
pg2:
; n2 b
    mov x, isr
c3:
    wait any edge 6
    clr flag, 4
    skip !xneg
    set flag, 4
    mov x, x + x
    skip !pin
    mov x, x + isr
    skip flag 4
    jmp c3
    set y, 1
    mov y, ::y
    mput mac.mula, y
    mput mac.macc, x
    mput mac.macc, x        ; ACC += n2 b << 16
; n1 a
    mov x, isr
c4:
    wait any edge 6
    clr flag, 4
    skip !xneg
    set flag, 4
    mov x, x + x
    skip !pin
    mov x, x + isr
    skip flag 4
    jmp c4
    mov y, x
; n1 b
    mov x, isr
c5:
    wait any edge 6
    clr flag, 4
    skip !xneg
    set flag, 4
    mov x, x + x
    skip !pin
    mov x, x + isr
    skip flag 4
    jmp c5
    mput mac.mula, x        ; A = n1 b
    set x, 1
    mput mac.give, x        ; engine 1 reads it next
; n0 a
    mov x, isr
c6:
    wait any edge 6
    clr flag, 4
    skip !xneg
    set flag, 4
    mov x, x + x
    skip !pin
    mov x, x + isr
    skip flag 4
    jmp c6
    mov osr, ::x
    ljmp pg3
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
pg3:
; n0 b
    mov x, isr
c7:
    wait any edge 6
    clr flag, 4
    skip !xneg
    set flag, 4
    mov x, x + x
    skip !pin
    mov x, x + isr
    skip flag 4
    jmp c7
    mov isr, x
    mov x, y                ; X = n1 a
    mov y, isr [8]          ; Y = n0 b
    clr flag, 4
    mov isr, null
; p3 a, p3 b, p2 a, p2 b: pass N edges each: enter at word 64-N of the page
cnt:
    page 3
    mov pc, ~pins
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
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    wait any edge 6
    set flag, 4 [24]
    clr flag, 4
; four passes, counted in flags 0 and 7
    skip flag 0
    jmp ca
    clr flag, 0
    skip flag 7
    jmp cb
    clr flag, 7
    ljmp final
ca:
    set flag, 0
    ljmp cnt
cb:
    set flag, 7
    ljmp cnt
tail:
    clr flag, 7
    mov x, y
    skip !xodd
    push                    ; N odd: one byte is left
    wait 1 flag 6           ; end of the frame
    ljmp start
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
; n3^n1^n0 of the raw nibble on uio2-5 (word 0-15)
    jmp even
    jmp odd
    jmp odd
    jmp even
    jmp even
    jmp odd
    jmp odd
    jmp even
    jmp odd
    jmp even
    jmp even
    jmp odd
    jmp odd
    jmp even
    jmp even
    jmp odd
; p1: each codeword is complete here
.wrap_target
final:
    wait any edge 6
    mov pins, osr           ; n0
    set pins, 0
    skip !xneg
    set pins, 1             ; n1
    clr flag, 1
    page 5 [1]             ; the pins settle
    mov pc, pins
even:
    jmp pin, s1one
    jmp s1zero
odd:
    jmp pin, s1zero
s1one:
    set flag, 1
    skip !flag 3
    jmp s3one
    skip !flag 2
    mov pins, ~osr [2]      ; 011: flip n0
    jmp nib [4]
s3one:
    skip !flag 2
    jmp w5
    skip !xneg              ; 101: flip n1
    set pins, 0
    skip xneg
    set pins, 1 [2]
    jmp nib
w5:
    jmp nib [6]
s1zero:
    nop [10]
nib:
    in pins, 4              ; the corrected nibble
    push iffull
    mov x, x + x
    out null, 1
    skip !flag 7
    jmp y--, yd
yd:
    skip flag 4
    jmp final
    skip !flag 7
    jmp fin
    mov osr, ::y            ; second half: n0 b, n1 b
    set y, 0
    set x, 1
    wait 1 flag 6
    mput mac.mul, x         ; ACC = A
    set flag, 7
    mget x, mac.acc0
.wrap
fin:
    ljmp tail
