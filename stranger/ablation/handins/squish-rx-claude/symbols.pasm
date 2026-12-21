; squish-rx, engine 0: flips -> symbol lengths -> bits.
; Pin IN_BASE+0 = DATA. CLKDIV 0, so TIME counts samples.
;   ISR = ~(TIME of the last flip), OSR = P = 5 * length of the last symbol.
; Every pass measures d = samples between two flips, exactly.
; Flags: 0 NEW   a data bit is ready (engine 1 clears it)
;        1 VAL   that bit's value
;        2 IDLE  to engine 1: the message is over (250+ samples of stillness);
;                from engine 2, or from here if the next flip came first
;        3 LONG  engine 2 -> here: still for 250+ samples (so d may have wrapped)
;        4 OPEN  a reference or snap symbol is still owed: may not end here
;        5 ERR   timing error (engine 1 reports and clears it)
.program squish_symbols
    set flag, 3             ; before the first flip the wire counts as idle
    jmp owed
start:                      ; this flip starts a message
    clr flag, 3      [3]    ; engine 1 reads OPEN before it is set again
owe:
    set flag, 4
owed:                       ; the next symbol must be 12 (reference or snap)
    wait any edge 0
    mov y, time
    mov x, isr
    mov isr, ~y
    mov x, x + y            ; X = d - 1
    skip !flag 3
    jmp start
    set y, 29
    mov y, y + y
    mov y, ~y
    mov x, x + y            ; X = d - 60
    set y, 1
    mov x, x + y            ; X = d - 59: 0..2 is a 12
    set y, 3
    skip x<y
    jmp owed_bad
    set x, 30
    mov x, x + x
    mov osr, x              ; P = 60
    clr flag, 4
data:                       ; the next symbol is P + 5 (bit 1) or P - 5 (bit 0)
    wait any edge 0
    mov y, time
    mov x, isr
    mov isr, ~y
    mov x, x + y            ; X = d - 1
    skip !flag 3
    jmp start
    mov y, ~osr
    mov x, x + y            ; X = d - P - 2
    skip !xneg
    jmp zero
    set y, 2                ; bit 1: d - P is 4..6, X is 2..4
    skip x>=y
    jmp one_bad
    set y, 5
    skip x<y
    jmp one_bad
    set flag, 1
    set flag, 0
    set x, 5
    mov y, osr
    mov y, y + x
    mov osr, y              ; P = P + 5
    set x, 20
    mov x, x + x
    mov x, x + x
    jmp x!=y, data
    jmp owe                 ; 80 samples = length 16: a wall
owed_bad:
    ljmp owed_check
one_bad:
    ljmp one_check
zero:
    ljmp zero_far
    nop                     ; padding: zero_far is word 0 of page 1
    nop                     ; padding: zero_far is word 0 of page 1
    nop                     ; padding: zero_far is word 0 of page 1
    nop                     ; padding: zero_far is word 0 of page 1
    nop                     ; padding: zero_far is word 0 of page 1
    nop                     ; padding: zero_far is word 0 of page 1
zero_far:
    mov x, ~x               ; bit 0: d - P is -6..-4, ~X is 5..7
    set y, 5
    skip x>=y
    jmp error
    set y, 8
    skip x<y
    jmp error
    clr flag, 1
    set flag, 0
    set x, 4
    mov x, ~x
    mov y, osr
    mov y, y + x
    mov osr, y              ; P = P - 5
    set x, 20
    mov x, x + x
    skip x==y
    jmp more
    ljmp owe                ; 40 samples = length 8: a wall
more:
    ljmp data
; Not a legal symbol: the start of the next message if d >= 250, else an error.
one_check:
    mov y, osr
    mov x, x + y            ; X = d - 2
    jmp check
owed_check:
    set y, 19
    mov x, x + y
    mov x, x + y
    mov x, x + y            ; X = d - 2
check:
    set y, 31
    mov y, y + y
    mov y, y + y
    mov y, y + y            ; 248
    skip x<y
    jmp fresh
error:
    set flag, 5
    wait any edge 0         ; skip flips until one comes after idle
    mov y, time
    mov x, isr
    mov isr, ~y
    mov x, x + y            ; X = d - 1
    skip !flag 3
    jmp fresh_long
    set y, 0
    mov y, ~y
    mov x, x + y            ; X = d - 2
    jmp check
fresh:                      ; 250+, but engine 2 had not said so yet
    set flag, 2
fresh_long:
    ljmp start
