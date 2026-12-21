; Engine 2 marks long high gaps so the 16-bit timer can wrap any
; number of times without aliasing a gap into an in-frame interval.
.program rate
.trap idle
high:
    wake flag 1
    wait 1 pin 0
    wake flag 1
    wait 0 pin 0 timeout
    skip !flag 1
    jmp start
    jmp high
idle:
    set flag, 2
    wake flag 1
    wait 0 pin 0
    skip !flag 1
    jmp start
    jmp high
start:
    wait 1 flag 4

; Find the least ticks/cell 196 + p/q allowed by every within-frame
; pair. For an edge (i,r), r = t - t0 - 196*i + 4, use R = q*r - p*i.
; Each pass finds the largest rise of R above an earlier minimum in
; the same frame. If > 4q, raise the rate to make that pair tight.
.define Q 12
.define NEG_P 13
.define LIMIT 14
.define BEST 15
.define LEFT 16
.define FROM 17
.define TO 18
.define BASE 19
    clr flag, 7                 ; 1 for final feasibility pass
    set x, 1
    set y, 0
rate:
    ; X = denominator, Y = negative numerator
    mov isr, x
    set x, Q
    mput mac.pw, x
    mov x, isr
    mput mac.wr, x
    mput mac.wr, y
    mov x, x + x
    mov x, x + x
    mput mac.wr, x
pass:
    set x, LIMIT
    mput mac.rd, x
    set y, BEST
    mput mac.pw, y
    mget x, mac.rdq
    mput mac.wr, x
    set y, BASE
    mput mac.pw, y
    mput mac.wr, x
    set x, 1
    mov isr, x
    in null, 7
    mov x, x + isr
    mov crc, x                  ; read pointer = 129
frame:
    set x, LIMIT
    mput mac.rd, x
    mget x, mac.rdq
    mov crc, crc swap
    mov crc, x                  ; min R = 4q (implicit first edge)
    mov crc, crc swap
    set x, LEFT
    mput mac.pw, x
    set x, 4
    mov isr, x
    in null, 6
    mput mac.wr, isr            ; first edge word

edge:
    mov y, crc
    mput mac.rd, y
    set x, 1
    mov x, x + y
    mov crc, x
    mget x, mac.rdq
    mov isr, x                  ; preserve packed word
    skip xneg
    jmp within
    ljmp endframe
within:
    mov osr, x
    out y, 6
    set x, NEG_P
    mput mac.rd, x
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.mul, x
    set x, Q
    mov y, osr
    mput mac.rd, x
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.macc, x
    mov crc, crc swap
    mov y, crc
    mget x, mac.acc0
    ; R below zero is already too early versus the first edge.
    skip !xneg
    jmp fail
    skip x>=y
    jmp minimum
    mov crc, crc swap
    skip !flag 7
    jmp maximum
    mov y, ~y
    mov x, x + y                ; rise - 1
    skip !xneg
    jmp again
    set y, BEST
    mput mac.rd, y
    mput mac.pw, y
    mget y, mac.rdq
    skip x>=y
    jmp again
    ljmp improve
minimum:
    mov crc, x
    mov crc, crc swap
    set y, LEFT
    mput mac.pw, y
    mput mac.wr, isr
    ljmp edge
maximum:
    ljmp update
again:
    ljmp edge
fail:
    set flag, 0
halt:
    jmp halt

; Save the two packed edge words giving the new largest rise.
improve:
    set y, 1
    mov x, x + y
    mput mac.wr, x
    set y, LEFT
    mput mac.rd, y
    set y, FROM
    mput mac.pw, y
    mget y, mac.rdq
    mput mac.wr, y
    mput mac.wr, isr
    ljmp edge

; Final pass includes the lower bound carried from the preceding frame.
update:
    set y, BASE
    mput mac.rd, y
    mput mac.pw, y
    mget y, mac.rdq
    skip x<y
    mput mac.wr, x
    ljmp edge

endframe:
    skip !flag 7
    jmp finalgap
    mov osr, isr
    out null, 14
    out x, 2
    set y, 3
    ljmp x!=y, frame
    set y, BEST
    mput mac.rd, y
    mget x, mac.rdq
    set y, LIMIT
    mput mac.rd, y
    mget y, mac.rdq
    ljmp x!=y, tighten
    set flag, 7
    ljmp pass
finalgap:
    ljmp check

early:
    ljmp fail
tighten:
    ; p' = r_to - r_from - 4, q' = i_to - i_from
    set x, FROM
    mput mac.rd, x
    mget osr, mac.rdq
    out x, 6
    mov x, ~x
    mov isr, osr
    set y, TO
    mput mac.rd, y
    mget osr, mac.rdq
    out y, 6
    mov x, x + y
    set y, 1
    mov x, x + y
    mov y, ~osr
    mov y, y + isr
    mov isr, x
    set x, 5
    mov y, y + x                ; -p'
    mov x, isr
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + y                ; 8q' - p'
    skip !xneg
    jmp early
    mov x, isr
    ljmp rate

; B = q*(earliest b - t0 + 6). Each edge requires R <= B <= R+4q.
; At this point B already includes every lower bound in the frame.
check:
    set x, LIMIT
    mput mac.rd, x
    mov crc, crc swap
    mget y, mac.rdq
    mov x, crc
    mov crc, crc swap
    mov x, x + y
    set y, BASE
    mput mac.rd, y
    mget y, mac.rdq
    skip x>=y
    jmp reject
    ; gap word holds g = D - 11760 + 4 (capped at 500).
    ; Form q*g - 60*p.
    mov osr, isr
    out x, 14
    mput mac.mula, x
    set x, Q
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.mul, x
    set x, NEG_P
    mput mac.rd, x
    set x, 30
    mov x, x + x
    mput mac.mula, x
    mget x, mac.rdq
    mput mac.macc, x
    set x, LIMIT
    mput mac.rd, x
    mget x, mac.rdq
    mov y, y + x
    mget x, mac.acc0
    mov x, ~x
    mov x, x + y
    set y, 1
    mov x, x + y                ; carry = B + 4q + 60p - q*g
    out y, 2
    mov osr, x
    set x, 3
    jmp x!=y, carry
    ; For D = N - t0 require carry <= 6q.
    set x, Q
    mput mac.rd, x
    mget y, mac.rdq
    mov x, y
    mov y, y + y
    mov y, y + x
    mov y, y + y
    mov x, osr
    skip !xneg
    jmp success
    skip x<y
    jmp compare
success:
    set flag, 5
    ljmp halt
compare:
    jmp x!=y, reject
    jmp success
reject:
    ljmp fail
carry:
    set x, LIMIT
    mput mac.rd, x
    mget y, mac.rdq
    mov x, osr
    skip !xneg
    mov x, y
    skip x>=y
    mov x, y
    set y, BASE
    mput mac.pw, y
    mput mac.wr, x
    ljmp frame
