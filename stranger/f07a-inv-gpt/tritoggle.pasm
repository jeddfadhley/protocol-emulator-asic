.program tritoggle
; Engine 0, one clock per tick. OUT shifts left with autopull at 16.
; P and Q are the low two bits of PINS in loopback. JMP_PIN is P.
frame:
    pull
    out y, 16              ; byte count, no CRC step on a wide OUT
    mov y, y + y
    mov y, y + y
    mov y, y + y           ; Y counts remaining payload bits
    mov crc, null
    clr flag, 0            ; clear for payload, set for CRC and padding
    jmp group

; Computed jumps use the low six bits. Keep these tables at 8 and 16.
quotient:
    jmp first_p            ; 000 -> PP
    jmp first_p            ; 001 -> PQ
    jmp first_p            ; 010 -> PB
    jmp first_q            ; 011 -> QP
    jmp first_q            ; 100 -> QQ
    jmp first_q            ; 101 -> QB
    jmp first_b [4]        ; 110 -> BP
    jmp first_b [4]        ; 111 -> BQ
remainder:
    jmp second_p
    jmp second_q
    jmp second_b [4]
    jmp second_p
    jmp second_q
    jmp second_b [4]
    jmp second_p
    jmp second_q

; Add +1 if P is low, -1 if high to toggle just P. Adding 2 mod 4
; toggles Q. Complementing both bits produces B in one pin write.
first_p:
    set x, 1
    skip !pin
    mov x, ~null
    mov x, x + pins
    mov pins, x [31]
    jmp second [31]
first_q:
    set x, 2
    mov x, x + pins [2]
    mov pins, x [31]
    jmp second [31]
first_b:
    mov pins, ~pins [31]
    jmp second [31]
second:
    set x, 8 [3]
    mov x, x + isr
    mov pc, x

second_p:
    set x, 1
    skip !pin
    mov x, ~null
    mov x, x + pins
    mov pins, x [27]
    jmp group
second_q:
    set x, 2
    mov x, x + pins [2]
    mov pins, x [27]
    jmp group
second_b:
    mov pins, ~pins [27]
    jmp group

end_mark:
    nop [31]
    set x, 1 [11]
both:
    mov pins, ~pins [31]
    nop [31]
    jmp x--, both [10]     ; two B events, 75 clocks apart
    mov pins, null         ; no edge if already home
    set x, 22
silence:
    nop [31]
    jmp x--, silence [31]
    jmp frame

group:
    skip !flag 0
    jmp !y, end_mark       ; finish only at a group boundary

; Seed ISR with 0x1001. After three shifts its top bit is
; set and its low six bits are 8 + v, the quotient table address.
    set x, 16
    mov isr, ::x           ; fall through to page 1 here, ISR = 0x0800
    set x, 1
    in x, 1
bit:
    jmp !y, exhausted
    jmp y--, take [4]
exhausted:
    ; On payload exhaustion snapshot CRC into OSR. After the eight
    ; CRC bits, continue shifting its zero low byte for any pad bits.
    skip flag 0
    mov osr, crc
    skip flag 0
    set y, 7               ; CRC bit 7 is about to be taken
    set flag, 0
take:
    out x, 1               ; also feeds the CRC unit
    in x, 1
    mov x, isr
    skip xneg
    jmp bit
    page 0
    mov pc, x
