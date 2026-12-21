; SEESAW framing and packing (engine 0).
;
; Input: flag 2 = event; pins 0-4 = count-1 of a finished burst; pin 5
; (JMP_PIN) = silence, pin 6 = a wire was not 0 then; flag 3 = C right.
; Output words (never 0, so the host can tell a word from an empty FIFO):
;   0x1ddd   six digits (three hex digits of the frame: T, data..., C)
;   0x0001, 0x001d, 0x01dd   the rest: a 1, then what is left over
;   0x800n   end of a good frame with n data bytes
;   0xC000   end of a bad frame: forget its words
; ISR = the word being built (a leading 1, then digits); Y = 5 - digits.
; OUT_RIGHT, PUSH_THRESH 16.
.program seesaw_frame
start:
    set y, 5
head:
    mov isr, null
    set x, 1
    in x, 4
digits:                     ; ---- before the end bursts ----
    wait 1 flag 2
    jmp pin, bad            ; silence without end bursts
    mov osr, pins
    out null, 1
    out x, 4                ; (count-1) >> 1
    jmp !x, digit           ; count 1, 2
    jmp x--, t1
t1: jmp !x, digit           ; count 3, 4
    jmp x--, t2
t2: jmp !x, end2            ; count 5, 6: the first end burst
junk:                       ; ---- a bad frame: wait for its end ----
    wait 1 flag 2
    jmp pin, bad
    jmp junk
digit:
    in pins, 2
    jmp y--, t3
t3: push iffull
    mov x, isr
    jmp !x, head            ; just pushed: begin a new word
    jmp digits
end2:                       ; ---- the second end burst ----
    wait 1 flag 2
    jmp pin, bad
    mov osr, pins
    out null, 1
    out x, 4
    jmp x--, t4
t4: jmp x--, t5
t5: jmp !x, last
    jmp junk
last:                       ; ---- then nothing but silence ----
    wait 1 flag 2
    jmp pin, check
    jmp junk
check:
    mov osr, pins [12]      ; (engine 1 needs 8 clocks to set flag 3)
    out null, 6
    out x, 1
    jmp x--, bad            ; a wire was left at 1
    mov osr, ~y             ; digits - 6
    out x, 2
    jmp x--, bad            ; digits - 2 not divisible by 4
    mov x, osr              ; data bytes (huge if digits < 6)
    set y, 15
    skip x<y
    jmp bad                 ; more than 14
    skip flag 3
    jmp bad                 ; C differs from the CRC
    push                    ; the rest of the digits
    set y, 8
    in y, 4
    in x, 12
    push
    jmp start
bad:
    set y, 12
    mov isr, null
    in y, 4
    in null, 12
    push
    jmp start
