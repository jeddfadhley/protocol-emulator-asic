; WEAVE-8 receiver, engine 1: s3 = n3^n2^n1^p3 for all 2N codewords
; (X: codewords 0..N-1, Y: N..2N-1, rings of N bits, first at bit 15), plane n3
; (ISR, first at bit 0), pin uio5 = n3 of the current codeword.
; OSR = K = 2^(16-N), the ring's insertion bit; later its count is a counter.
; Flags: 1/2/3 syndrome bits s1/s2/s3, 4 last codeword of the half-plane.
; Written by gen_pasm.py
.program synd3
start:
; header: 8 edges; X = syndrome, Y = this engine's bit
    set x, 0
    set y, 0
    wait any edge 6
    skip !pin
    mov y, ~null
    skip !pin
    mov x, ~x
    wait any edge 6
    skip !pin
    mov x, ~x
    wait any edge 6
    skip !pin
    mov x, ~x
    wait any edge 6
    wait any edge 6
    skip !pin
    mov x, ~x
    clr flag, 3
    skip !xneg
    set flag, 3
    wait any edge 6
    wait any edge 6
    mov pins, y      [11]  ; raw bit; flag 1 is ready after this
    skip flag 3
    jmp hok
    skip flag 2
    jmp hok
    skip flag 1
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
; n3 a: ring ^= DAT
rl1:
    wait any edge 6
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp pin, rd1
    skip !flag 3
    mov x, x + osr
    jmp rc1
rd1:
    skip flag 3
    mov x, x + osr
rc1:
    skip flag 4
    jmp rl1
    mov isr, ::x            ; keep this half-plane
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw1
sw1:
    mov y, ~y
; n3 b: ring ^= DAT
rl2:
    wait any edge 6
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp pin, rd2
    skip !flag 3
    mov x, x + osr
    jmp rc2
rd2:
    skip flag 3
    mov x, x + osr
rc2:
    skip flag 4
    jmp rl2
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw2
sw2:
    mov y, ~y
    ljmp pg2
    nop
    nop
    nop
pg2:
; n2 a: ring ^= DAT
rl3:
    wait any edge 6
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp pin, rd3
    skip !flag 3
    mov x, x + osr
    jmp rc3
rd3:
    skip flag 3
    mov x, x + osr
rc3:
    skip flag 4
    jmp rl3
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw3
sw3:
    mov y, ~y
; n2 b: ring ^= DAT
rl4:
    wait any edge 6
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp pin, rd4
    skip !flag 3
    mov x, x + osr
    jmp rc4
rd4:
    skip flag 3
    mov x, x + osr
rc4:
    skip flag 4
    jmp rl4
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw4
sw4:
    mov y, ~y
; n1 a: ring ^= DAT
rl5:
    wait any edge 6
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp pin, rd5
    skip !flag 3
    mov x, x + osr
    jmp rc5
rd5:
    skip flag 3
    mov x, x + osr
rc5:
    skip flag 4
    jmp rl5
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw5
sw5:
    mov y, ~y
    ljmp pg3
    nop
    nop
pg3:
; n1 b: ring ^= DAT
rl6:
    wait any edge 6
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp pin, rd6
    skip !flag 3
    mov x, x + osr
    jmp rc6
rd6:
    skip flag 3
    mov x, x + osr
rc6:
    skip flag 4
    jmp rl6
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw6
sw6:
    mov y, ~y
; n0 a: only count
id7:
    wait any edge 6 [5]
    skip flag 4
    jmp id7
; n0 b: only count
id8:
    wait any edge 6 [5]
    skip flag 4
    jmp id8
; p3 a: ring ^= DAT
rl9:
    wait any edge 6
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp pin, rd9
    skip !flag 3
    mov x, x + osr
    jmp rc9
rd9:
    skip flag 3
    mov x, x + osr
rc9:
    skip flag 4
    jmp rl9
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw9
sw9:
    mov y, ~y
    ljmp pg4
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
pg4:
; p3 b: ring ^= DAT
rl10:
    wait any edge 6
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp pin, rd10
    skip !flag 3
    mov x, x + osr
    jmp rc10
rd10:
    skip flag 3
    mov x, x + osr
rc10:
    skip flag 4
    jmp rl10
; swap X and Y without a spare register
    mov x, x + y
    mov y, ~y
    mov y, y + x
    mov y, ~y
    mov x, x + y
    jmp y--, sw10
sw10:
    mov y, ~y
; p2 a: only count
id11:
    wait any edge 6 [5]
    skip flag 4
    jmp id11
    mov osr, null           ; OSR count = 16-N: N more shifts empty it
    page 5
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
; p2 b: only count
id12:
    wait any edge 6 [5]
    skip flag 4
    jmp id12
; p1 a: each codeword is complete here: correct this engine's bit
fa:
    wait any edge 6
    mov pins, isr
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    out null, 1
    clr flag, 4
    skip !osre
    set flag, 4
    nop [1]
    skip flag 3
    jmp na
    skip flag 2
    jmp na
    skip flag 1
    jmp na
    mov pins, ~isr
na:
    in null, 1
    skip flag 4
    jmp fa
; second half: fetch the plane parked in the MAC, pass the MAC on
    mget isr, mac.acc0
    set x, 2
    mput mac.give, x
    set flag, 5
    mov isr, ::isr
    mov x, y
    set y, 0
    ljmp pg6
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
pg6:
; p1 b: each codeword is complete here: correct this engine's bit
fb:
    wait any edge 6
    mov pins, isr
    clr flag, 3
    skip !xneg
    set flag, 3
    mov x, x + x
    jmp y--, yd
yd:
    nop [2]
    nop [1]
    skip flag 3
    jmp nb
    skip flag 2
    jmp nb
    skip flag 1
    jmp nb
    mov pins, ~isr
nb:
    in null, 1
    skip flag 4
    jmp fb
; p0: pass 2N edges, then the frame is over
    mov x, ~y
p0l:
    wait any edge 6
    wait any edge 6
    jmp x--, p0l
    set flag, 5
    set flag, 6
    ljmp start
