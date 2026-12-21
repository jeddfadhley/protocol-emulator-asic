; TALLY receiver, engine 2: checks every DAT edge.
; IN_BASE = 8: pin 0 = CLK, pin 1 = DAT. JMP_PIN = 9 = DAT.
; An edge at sample x needs CLK low from x-20 to x+19:
;   while CLK is high and for 20 clocks after its fall DAT must not move;
;   after an edge CLK must stay low for 20 clocks.
; Flag DATE: a DAT edge happened (engine 0 clears it at each new burst and
; rejects it inside a burst). Flag DERR: a bad edge.
.program tally_dat
.define DATE 5
.define DERR 6
start:
    jmp pin, w1
    jmp w0

e0:                         ; DAT fell
    set flag, DATE
    set y, 6                ; x+4
l0: jmp pin, e1             ; moved again
    jmp y--, l0
    mov x, pins             ; x+19: CLK still low?
    skip !xodd
    jmp err
w0:                         ; CLK low, DAT 0: an edge is allowed now
    wake pin
    wait 1 pin 0
    jmp pin, e1
h0: wake pin                ; CLK high, DAT 0
    wait 0 pin 0            ; CLK fell at a
    set y, 7
k0: jmp pin, err            ; a+2, a+4, ... a+16
    jmp y--, k0
    jmp pin, err            ; a+18
    jmp pin, err            ; a+19; an edge from a+20 on is allowed
    jmp w0

e1:                         ; DAT rose
    set flag, DATE
    set y, 4
l1: skip pin
    jmp e0                  ; moved again
    jmp y--, l1
    mov x, pins             ; x+19
    skip !xodd
    jmp err
w1:                         ; CLK low, DAT 1
    wake !pin
    wait 1 pin 0
    skip pin
    jmp e0
h1: wake !pin               ; CLK high, DAT 1
    wait 0 pin 0
    set y, 4
k1: skip pin                ; a+2, a+5, ... a+14
    jmp err
    jmp y--, k1
    skip pin                ; a+17
    jmp err
    skip pin                ; a+19
    jmp err
    jmp w1

err:
    set flag, DERR
    jmp start
