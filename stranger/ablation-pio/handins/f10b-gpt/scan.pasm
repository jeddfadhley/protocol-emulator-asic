.program scan
; X starts at zero and returns to zero at the end of every group.
start:
    set flag,3
    mov isr,~null           ; top four bits are the still-eligible wires
    wait 1 flag 2 [14]
carry:
    jmp x--,div             ; initial underflow, then one decrement per 3
div:
    jmp pin,one [1]         ; sample the pulse every two clocks
    set pins,0
    jmp first
one:
    jmp pin,two [1]
    set pins,1
    jmp first
two:
    jmp pin,carry
    set pins,2
first:
    mov x,~x                ; a = floor(L/3), b = L%3 stored on 5..6

.wrap_target
    mov osr,isr
    out null,12
bit:
    out y,1                 ; scan wires in ascending order
    jmp !y,put              ; previously toggled
    jmp x--,put             ; skip eligible wires until rank X
    set y,0                 ; chosen, X underflow prevents a second choice
put:
    in y,1
    jmp !osre,bit

    mov osr,isr
    out null,12 [6]
    jmp pin,fall
    mov pins,~osr
    jmp next
fall:
    mov pins,osr [1]
next:
    mov x,osr
    jmp !x,start [3]        ; empty mask means group complete
    mov osr,pins
    set pins,0              ; b, then c from frame, then default rank zero
    out x,2
.wrap
