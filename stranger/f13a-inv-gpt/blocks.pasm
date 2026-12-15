.program blocks
; Engine 1, MAC owner. CRC = DMA0 row address, CRC_X = remaining
; payload blocks (zero for header). OUT takes low bits first.
    jmp next
extra:
    set flag, 7
    jmp extra
next:
    wait 1 flag 0
    skip !flag 1            ; another block before a required gap
    jmp extra

; One dot product with [33,65,97,129,1,32] gives the unreduced
; A + 32*B. A <= 20, B <= 44. PB advances to the base-5 weights.
    set x, 1
    mput mac.bias, x
    mov isr, x
    in null, 7
    mput mac.pb, isr        ; 128
    mov x, crc
    mput mac.pa, x
    set x, 6
    mput mac.run, x
    in null, 1              ; 256, start of mod-5 table
    mget osr, mac.acc0
    out x, 5
    mov x, x + isr
    mput mac.rd, x
    out x, 6
    mov x, x + isr
    mget y, mac.rdq         ; Y = A
    mput mac.rd, x
    mget x, mac.rdq         ; X = B
    jmp !y, parity

; A != 0. Compute w = B * inv(A) mod 5, keeping A for subtraction.
    mput mac.mula, x
    set x, 5
    mov isr, x
    in null, 6              ; 320, inverse table
    mov x, isr
    mov x, x + y
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.mul, x
    set x, 1
    mov isr, x
    in null, 8
    mget x, mac.acc0
    mov x, x + isr
    mput mac.rd, x
    mget x, mac.rdq
    jmp !x, check1
    jmp x--, repair         ; positions 1..4 -> offsets 0..3
check1:
    set x, 4
    jmp repair
parity:
    jmp !x, value           ; A = B = 0
    mov y, x                ; subtract B from r6
    set x, 5
repair:
    mov x, x + crc
    mput mac.pw, x
    mput mac.rd, x
    jmp y--, negate
negate:
    mov y, ~y               ; -(magnitude)
    mget x, mac.rdq
    mov x, x + y
    set y, 5
    skip !xneg
    mov x, x + y
    mput mac.wr, x
value:
    set x, 1
    mput mac.bias, x
    mov x, crc
    mput mac.pa, x
    set y, 4
    mput mac.run, y         ; [125,25,5,1] dot corrected data
    set y, 8
    mov x, x + y
    mov osr, x
    out x, 7                ; (address + 8) mod 128
    mov crc, x
    mov crc, crc swap
    mov y, crc
    mget x, mac.acc0
    jmp !y, header

; Data. Bits above bit 7 must all be zero.
    mov isr, x
    mov osr, x
    out null, 8
    out x, 8
    jmp !x, byte_ok
    jmp bad
byte_ok:
    jmp y--, count
count:
    skip x!=y              ; X = 0, set gap due if Y just reached 0
    set flag, 1
    jmp deliver
header:
    jmp !x, bad
    set y, 17
    skip x<y
    jmp bad
    mov y, x
    mov isr, x
deliver:
    mov crc, y
    mov crc, crc swap
    push                    ; RX DMA1 appends one final host word
    ljmp next
bad:
    set flag, 7
    jmp bad
