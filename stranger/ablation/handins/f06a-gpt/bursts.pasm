.program bursts
; Engine 1. CLK is JMP_PIN (8), DAT is IN_BASE (9).
; ISR = 2*(pulse count - 1) + DAT, plus 16 for a start burst.
; Flags 2..0 = symbol, 3 = ready, 4 = idle/end, 5 = reject.
; Flag 6 remembers a DAT edge. Flag 7 guards CLK high through fall+19.
    set flag, 4
.wrap_target
first:
    wait 1 gpio 8
    mov osr, ~time
    set flag, 7
    clr flag, 4
    mov x, pins
    skip xodd
    jmp bad
    set x, 17
    mov isr, x
    mov x, osr
fall:
    wait 0 gpio 8
    mov x, x + time
    mov osr, ~time
    ; X = high - 1. Check 39 <= X < 60.
    set y, 20
    mov y, y + y
    jmp y--, lower
lower:
    skip x>=y
    jmp bad
    set y, 30
    mov y, y + y
    skip x<y
    jmp bad
    clr flag, 6 [7]       ; +12
    clr flag, 7           ; +20
    mov x, isr
    set y, 8
    jmp x!=y, more
    ljmp finish
more:
    set y, 9
    skip x!=y
    jmp bad
    set y, 25
    jmp x!=y, rising
    ljmp after_start
bad:
    set flag, 5
stop:
    jmp stop
rising:
    set y, 31
    mov y, y + y
    jmp y--, armed
armed:
    mov x, osr
    wait 1 gpio 8
    mov osr, ~time
    set flag, 7
    mov x, x + time
    ; X = low, Y = 61
    skip x>=y
    jmp short
    ljmp long_gap
short:
    skip !flag 6
    jmp bad
    set y, 20
    mov y, y + y
    skip x>=y
    jmp bad
    set y, 2
    mov y, y + isr
    mov isr, y
    mov x, osr
    jmp fall

    nop
    nop
; Page 1. MOV PC, ISR dispatches here. The consumer clears all bits.
    jmp send
    jmp one
    jmp two
    jmp three
    jmp four
    jmp five
    jmp six
    jmp seven
seven:
    set flag, 2
three:
    set flag, 1
one:
    set flag, 0
    jmp send
six:
    set flag, 1
four:
    set flag, 2
    jmp send
five:
    set flag, 2
    jmp one
    ; 17,19,21,23 are premature ends of a start burst.
    jmp reject
    nop
    jmp reject
    nop
    jmp reject
    nop
    jmp reject
send:
    set flag, 3
    ; 25 = completed start marker, no symbol
new_burst:
    mov isr, null
    in pins, 1
    mov x, osr
    ljmp fall
two:
    set flag, 1
    jmp send
reject:
    ljmp bad
long_gap:
    set y, 20
    mov y, y + y
    mov y, y + y
    mov y, y + y
    skip x>=y
    jmp reject
    jmp x--, max_gap
max_gap:
    set y, 15
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + y
    skip x<y
    jmp reject
    mov pc, isr
finish:
    set flag, 4
    set flag, 3
    ; Check for another rise through sample 599 inclusive.
    set x, 17
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
guard:
    jmp pin, reject
    jmp x--, guard
    jmp pin, reject [19]  ; +579
    jmp pin, reject       ; +599, wrap to first
.wrap
after_start:
    ; A start burst (25) must be followed by a long gap.
    mov x, osr
    wait 1 gpio 8
    mov osr, ~time
    set flag, 7
    mov x, x + time
    ljmp long_gap


