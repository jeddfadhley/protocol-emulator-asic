; Engine 2: [8,4,4] syndrome and correction.
; A codeword is n3 n2 n1 n0 followed by n0 n1 n2 n3, the second half XOR
; the parity P of n (p3 = n0^P, p2 = n1^P, p1 = n2^P, p0 = n3^P). Engine 1
; sends q = p ^ P(received n), so syndrome bit = n_i ^ q_i: compare n read
; backwards with q. Weight 0/1: n is right. 3: n has the error and P was
; wrong, so n = ~reverse(q). 2/4: uncorrectable (flag 7).
; IN_BASE = JMP_PIN = 0, OUT_BASE = 0 (8 pins, answer on 4-7), IN shifts
; left, OUT shifts right, PULL_THRESH = 4 (no autopull) for jmp !osre.
.program weave_fix
.wrap_target
    set x, 3
a:  wait 1 flag 1
    in pins, 1
    jmp x--, a
    mov osr, isr            ; n, n0 first
    set y, 4                ; 4 - syndrome weight
b:  wait 1 flag 1
    in pins, 1              ; ISR[7:0] = n q
    out x, 1
    jmp pin, one
    jmp !x, next
mis:
    jmp y--, next
next:
    jmp !osre, b
    jmp !y, bad             ; weight 4
    jmp y--, w3
w3: jmp !y, flip            ; weight 3
    jmp y--, w2
w2: jmp !y, bad             ; weight 2
keep:
    mov pins, isr           ; n on pins 4-7
done:
    set flag, 2
.wrap
one:
    jmp !x, mis
    jmp next
flip:
    mov osr, ::isr
    out null, 8
    mov pins, ~osr          ; ~reverse(q) on pins 4-7
    jmp done
bad:
    set flag, 7
    jmp keep
