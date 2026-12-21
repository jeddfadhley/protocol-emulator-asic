; QUARUN receiver, engine 1: CRC-8, message length, and the status word.
; Takes the events of runs_a.pasm (flags 0-3, see there). OUT shifts right.
;
; The CRC (polynomial 0x2F, no CRC unit, no XOR): ISR keeps the LFSR's past
; feedback bits, newest in bit 0. The next one is
;   f(i) = data(i) ^ f(i-3) ^ f(i-5) ^ f(i-6) ^ f(i-7) ^ f(i-8)
; (taps x^5 x^3 x^2 x^1 x^0), and bit 0 of a SUM is the XOR of the bits 0.
; The register is 0 after payload + check byte when the last 8 f are all 0.
;
; Y = 32 - k after k symbols.
;
; Status words, never 0:
;   n (1..16)                     a good message of n bytes
;   1 r i kkkkkkkkkkkkk           no message: k symbols were received;
;                                 r = 1: the frame closed, but its length or
;                                 check byte is wrong; i = 1: the idle after
;                                 the last closed frame was too short
.program check
reset:
    clr flag, 7
    mov isr, null
    set y, 16
    mov y, y + y
.wrap_target
    wait 1 flag 2
    skip !flag 3
    jmp event
    jmp y--, bits
    set flag, 7             ; symbol 33: words 4-7 from here
bits:
    mov osr, isr
    out null, 2
    mov x, osr              ; f(i-3)
    out null, 2
    mov x, x + osr          ; f(i-5)
    out null, 1
    mov x, x + osr
    out null, 1
    mov x, x + osr
    out null, 1
    mov x, x + osr          ; f(i-8)
    skip !flag 1
    mov x, ~x               ; flips bit 0: data bit 1
    in x, 1
    mov osr, isr
    out null, 2
    mov x, osr
    out null, 2
    mov x, x + osr
    out null, 1
    mov x, x + osr
    out null, 1
    mov x, x + osr
    out null, 1
    mov x, x + osr
    skip !flag 0
    mov x, ~x
    in x, 1
.wrap                       ; at most 34 ticks a symbol; a run has 43 or more
event:
    clr flag, 3
    skip flag 0
    jmp bad                 ; not a closed frame
    mov osr, isr
    out x, 8
    jmp !x, crc_ok
    jmp bad
crc_ok:
    mov isr, y              ; keep Y for a bad count
    mov x, ~y
    set y, 16
    mov y, y + y
    mov x, x + y            ; k - 1
    mov osr, x
    out x, 2
    set y, 3
    jmp x!=y, bad_k         ; k is not a multiple of 4
    mov x, osr              ; k/4 - 1 = payload bytes
    jmp !x, bad_k
    set y, 17
    skip x<y
    jmp bad_k
    mov isr, x
    push
    jmp reset
bad_k:
    mov y, isr
bad:
    set x, 1
    mov isr, x              ; bit 15
    set x, 0
    skip !flag 0
    set x, 1
    in x, 1                 ; r
    set x, 0
    skip !flag 1
    set x, 1
    in x, 1                 ; i
    mov x, ~y
    set y, 31
    mov x, x + y
    set y, 2
    mov x, x + y            ; k
    in x, 13
    push
    ljmp reset
