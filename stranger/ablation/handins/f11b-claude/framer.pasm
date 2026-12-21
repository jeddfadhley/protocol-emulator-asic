; Engine 0: takes N, d0, d1, ... (one plain value per word) from the host and
; emits the bit stream  [N as 8 bits] [data bytes] [CRC-8]  one bit at a time to
; engine 2 (which drops the first 4 bits: N is a byte for the CRC, 4 bits on the wire).
;   flag 0 = bit valid (engine 2 clears it), flag 1 = bit, flag 2 = end of message
;
; CRC-8 0x31 without the CRC unit and without XOR. Let f(t) = data(t) ^ c7(t) be
; the feedback bit. It is injected at bits 0, 4 and 5, so it reaches bit 7 after
; 8, 4 and 3 steps:  c7(t) = f(t-8) ^ f(t-4) ^ f(t-3).
; ISR holds the past f bits, newest at bit 0. State 0xFF <=> history 0xEF.
; The check bits are the same c7 with f = 0 fed in.
; The MAC accumulator counts the bytes left: -N, +1 per byte, 0 = done.
.program framer
.wrap_target
start:
    pull                    ; N
    mov x, osr
    set y, 0
    mov y, ~y
    mput mac.mula, y        ; A = -1
    mput mac.mul, x         ; ACC = -N
    set x, 7
    in x, 3
    set x, 15
    in x, 5                 ; history = 1110_1111
byte:
    out null, 8             ; the value is in the low 8 bits
bit:
    set y, 0
    mov x, ::isr            ; f(t-1) at bit 15, f(t-2) at bit 14, ...
    mov x, x + x
    mov x, x + x
    skip !xneg              ; f(t-3)
    mov y, ~y
    mov x, x + x
    skip !xneg              ; f(t-4)
    mov y, ~y
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    skip !xneg              ; f(t-8)
    mov y, ~y               ; y = c7 (0 or 0xFFFF)
    out x, 1                ; data bit
    wait 0 flag 0  [15]     ; engine 2 took the last bit (and has read flag 1)
    skip xodd
    clr flag, 1
    skip !xodd
    set flag, 1
    set flag, 0
    skip !xodd
    mov y, ~y               ; f = c7 ^ data
    in y, 1
    jmp !osre, bit
    mget x, mac.acc0
    jmp !x, check
    set y, 0
    mov y, ~y
    mput mac.macc, y        ; ACC += 1
    pull
    jmp byte
check:
    mov osr, null
    out null, 8             ; OSR count: 8 bits to go
cbit:
    set y, 0
    mov x, ::isr
    mov x, x + x
    mov x, x + x
    skip !xneg
    mov y, ~y
    mov x, x + x
    skip !xneg
    mov y, ~y
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    skip !xneg
    mov y, ~y
    mov x, y
    wait 0 flag 0  [15]
    skip xodd
    clr flag, 1
    skip !xodd
    set flag, 1
    set flag, 0
    in null, 1
    out null, 1
    ljmp !osre, cbit
    wait 0 flag 0  [15]
    set flag, 2             ; end of message
    set flag, 0
.wrap
