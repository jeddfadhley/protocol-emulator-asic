; SEESAW check byte (engine 1), without the CRC unit and without an XOR.
;
; The frame's bits b (T as 4 bits, data, C) are divided by
; P = x^8+x^4+x^3+x^2+1.  The quotient bits obey
;     u[n] = b[n] ^ u[n-4] ^ u[n-5] ^ u[n-6] ^ u[n-8]
; and C is right exactly when the last 8 quotient bits are 0.  The low bit of
; a SUM is the XOR of the low bits, so the ISR (the quotient's history, newest
; bit at bit 0) is shifted, added up and only bit 0 of the sum is kept.
; The history 0xBF at the start stands for the initial value 0xFF fed with
; the four 0 bits above T.
;
; IN_BASE = 0, JMP_PIN = 5 (silence), OUT_RIGHT.  Flag 1: event.  Flag 3: C right.
.program seesaw_crc
init:
    mov isr, null
    set x, 5
    in x, 3
    set x, 31
    in x, 5                 ; ISR = 0xBF
.wrap_target
loop:
    wait 1 flag 1
    jmp pin, silence
    mov osr, pins           ; count-1: bits 1,0 = the digit
    out null, 1
    mov y, osr              ; low bit of Y = the digit's first bit
    out null, 1
    out x, 1
    jmp x--, loop           ; count-1 >= 4: an end burst, not a digit
    mov x, pins             ; low bit of X = the digit's second bit
    mov osr, isr
    out null, 2
    mov x, x + osr          ; second bit: delay 4 of u[n+1] is history bit 2
    out null, 1
    mov x, x + osr          ; bit 3
    mov y, y + osr
    out null, 1
    mov x, x + osr          ; bit 4
    mov y, y + osr
    out null, 1
    mov y, y + osr          ; bit 5
    out null, 1
    mov x, x + osr          ; bit 6
    out null, 1
    mov y, y + osr          ; bit 7
    in y, 1
    in x, 1
.wrap
silence:
    mov osr, isr
    out x, 8                ; the last 8 quotient bits
    clr flag, 3
    jmp x--, init
    set flag, 3
    jmp init
