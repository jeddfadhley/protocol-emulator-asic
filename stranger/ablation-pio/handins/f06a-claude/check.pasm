; TALLY receiver, engine 2: check byte and padding -> BAD on pin 6.
; IN_BASE = 0, SET_BASE = OUT_BASE = 6 (one pin), IN shifts left, OUT shifts
; right, PULL_THRESH = 8, CLKDIV 0. At most 15 clocks per event (17 apart).
; Words 0-5 are a jump table: `mov pc, pins` goes to pins 2:0 = M junk B
; (pins 3-5 are driven 0).
; OSR = c c, MSB next at bit 0; ISR collects the next c = rotl(c) ^ byte;
; Y = 1 once this byte differs from c. After each byte BAD = Y, so after the
; last byte BAD says whether the check byte was wrong.
.program tally_check
    jmp zero
    jmp one
    jmp zero
    jmp one
    jmp end
start:                      ; c = 0x5A = 01011 010
    set y, 1                ; no byte yet: BAD
    set x, 11
    in x, 5
    set x, 2
    in x, 3
bend:
    in isr, 8               ; c c
    mov osr, ::isr          ; count = 0
    mov pins, y
    set y, 0
.wrap_target
top:
    wait 1 gpio 7
    out x, 1                ; X = c[t]; bit 0 of OSR = c[t+1]
    mov pc, pins
one:
    set pins, 1             ; a 1 after the last byte: bad padding
    jmp x--, same
    set y, 1
same:
    mov x, ~osr
    in x, 1
tail:
    jmp !osre, top
    jmp bend
zero:
    in osr, 1
    jmp !x, tail
    set y, 1
    jmp tail
end:                        ; OSR count = bits after the last byte + 1
    out null, 4
    jmp !osre, top          ; at most 2 left over: good
    set pins, 1
.wrap
