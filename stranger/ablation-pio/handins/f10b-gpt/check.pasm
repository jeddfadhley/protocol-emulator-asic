.program check
; Bytes arrive last first. X starts at len(data), i.e. the weight
; of the first byte minus one. Y holds the complement of a sum.
    pull
    out x,16
    set y,6                ; the reduction loop below adds the seventh unit
    mov y,~y
byte:
    mov isr,x
    in null,4
    mov pins,isr           ; save X on 12..15 before frame writes 4..11
    wait 1 flag 0
repeat_byte:
    mov isr,x              ; repeat count
    mov osr,pins
    out x,8                ; byte, with saved index now at bottom of OSR
    jmp test
add_one:
    jmp y--,test
test:
    jmp x--,add_one
    mov x,isr
    jmp x--,repeat_byte
    out x,4                ; recover original index
    set flag,1             ; allow frame to advance
    jmp x--,byte

; X = 6 + weighted sum. Count down Y modulo 251, starting at 250.
; One unconditional iteration before testing X gives X+1 iterations.
    mov x,~y
    set y,5
    mov osr,~y
    out isr,8              ; ISR = 250
    mov y,isr
reduce:
    jmp y--,more
    mov y,isr
more:
    jmp x--,reduce

; The residue is 250 - Y. Leave it for frame in loopback pins 8..15.
    mov x,isr
    jmp subtract
minus:
    jmp x--,subtract
subtract:
    jmp y--,minus
    mov pins,x
