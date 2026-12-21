; WEAVE-8 receiver, engine 2: s2 = n3^n2^n0^p2 for all 2N codewords
; (X: codewords 0..N-1, Y: N..2N-1, rings of N bits, first at bit 15), plane n2
; (ISR, first at bit 0), pin uio4 = n2 of the current codeword.
; OSR = K = 2^(16-N), the ring's insertion bit; later its count is a counter.
; Flags: 1/2/3 syndrome bits s1/s2/s3, 4 last codeword of the half-plane.
; Written by gen_pasm.py
.program synd2
start:
; header: 8 edges; X = syndrome, Y = this engine's bit
    set x, 0
    set y, 0
    wait any edge 6
    skip !pin
    mov x, ~x
    wait any edge 6
    skip !pin
    mov y, ~null
    skip !pin
    mov x, ~x
    wait any edge 6
    wait any edge 6
    skip !pin
    mov x, ~x
    wait any edge 6
    wait any edge 6
    skip !pin
    mov x, ~x
    clr flag, 2
    skip !xneg
    set flag, 2
    wait any edge 6
    mov pins, y      [11]  ; raw bit; flag 1 is ready after this
    skip flag 3
    jmp hok
    skip flag 2
    jmp hok
    skip !flag 1
    jmp hok
    mov pins, ~y
hok:
    wait any edge 6
    set x, 1
    page 1
    mov pc, pins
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
    mov osr, x
    set x, 0
    set y, 0
; n3 a: only count
id1:
    wait any edge 6 [5]
    skip flag 4
    jmp id1
; n3 b: only count
id2:
    wait any edge 6 [5]
    skip flag 4
    jmp id2
; n2 a: ring ^= DAT
rl3:
    wait any edge 6
    clr flag, 2
    skip !xneg
    set flag, 2
    mov x, x + x
    jmp pin, rd3
    skip !flag 2
    mov x, x + osr
    jmp rc3
rd3:
    skip flag 2
    mov x, x + osr
rc3:
    skip flag 4
    jmp rl3
    mov isr, ::x            ; keep this half-plane
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw3
sw3:
    mov y, ~y
; n2 b: only count
id4:
    wait any edge 6 [5]
    skip flag 4
    jmp id4
; n1 a: copy n3^n2 from engine 1 (flag 3)
    set x, 0
cl5:
    wait any edge 6 [4]
    mov x, x + x
    skip !flag 3
    mov x, x + osr
    skip flag 4
    jmp cl5
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw5
sw5:
    mov y, ~y
    ljmp pg2
pg2:
; n1 b: copy n3^n2 from engine 1 (flag 3)
    set x, 0
cl6:
    wait any edge 6 [4]
    mov x, x + x
    skip !flag 3
    mov x, x + osr
    skip flag 4
    jmp cl6
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw6
sw6:
    mov y, ~y
; n0 a: ring ^= DAT
rl7:
    wait any edge 6
    clr flag, 2
    skip !xneg
    set flag, 2
    mov x, x + x
    jmp pin, rd7
    skip !flag 2
    mov x, x + osr
    jmp rc7
rd7:
    skip flag 2
    mov x, x + osr
rc7:
    skip flag 4
    jmp rl7
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw7
sw7:
    mov y, ~y
; n0 b: ring ^= DAT
rl8:
    wait any edge 6
    clr flag, 2
    skip !xneg
    set flag, 2
    mov x, x + x
    jmp pin, rd8
    skip !flag 2
    mov x, x + osr
    jmp rc8
rd8:
    skip flag 2
    mov x, x + osr
rc8:
    skip flag 4
    jmp rl8
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw8
sw8:
    mov y, ~y
; p3 a: only count
id9:
    wait any edge 6 [5]
    skip flag 4
    jmp id9
; p3 b: only count
id10:
    wait any edge 6 [5]
    skip flag 4
    jmp id10
    ljmp pg3
    nop
    nop
pg3:
; p2 a: ring ^= DAT
rl11:
    wait any edge 6
    clr flag, 2
    skip !xneg
    set flag, 2
    mov x, x + x
    jmp pin, rd11
    skip !flag 2
    mov x, x + osr
    jmp rc11
rd11:
    skip flag 2
    mov x, x + osr
rc11:
    skip flag 4
    jmp rl11
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw11
sw11:
    mov y, ~y
; p2 b: ring ^= DAT
rl12:
    wait any edge 6
    clr flag, 2
    skip !xneg
    set flag, 2
    mov x, x + x
    jmp pin, rd12
    skip !flag 2
    mov x, x + osr
    jmp rc12
rd12:
    skip flag 2
    mov x, x + osr
rc12:
    skip flag 4
    jmp rl12
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw12
sw12:
    mov y, ~y
    mov osr, null           ; OSR count = 16-N: N more shifts empty it
    page 4
    mov pc, pins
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
; 16-N times: entered at word N-1 of the page
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
; p1 a: each codeword is complete here: correct this engine's bit
fa:
    wait any edge 6
    mov pins, isr
    clr flag, 2
    skip !xneg
    set flag, 2
    mov x, x + x
    nop [3]
    nop [1]
    skip flag 3
    jmp na
    skip flag 2
    jmp na
    skip !flag 1
    jmp na
    mov pins, ~isr
na:
    in null, 1
    skip flag 4
    jmp fa
    wait 1 flag 5
; second half: fetch the plane parked in the MAC, pass the MAC on
    mget isr, mac.acc1
    set x, 0
    mput mac.give, x
    set flag, 6
    mov isr, ::isr
    mov x, y
    set y, 0
    ljmp pg5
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
pg5:
; p1 b: each codeword is complete here: correct this engine's bit
fb:
    wait any edge 6
    mov pins, isr
    clr flag, 2
    skip !xneg
    set flag, 2
    mov x, x + x
    out null, 1
    clr flag, 4
    skip !osre
    set flag, 4
    nop [1]
    skip flag 3
    jmp nb
    skip flag 2
    jmp nb
    skip !flag 1
    jmp nb
    mov pins, ~isr
nb:
    in null, 1
    skip flag 4
    jmp fb
    wait 1 flag 5           ; end of the frame
    ljmp start
