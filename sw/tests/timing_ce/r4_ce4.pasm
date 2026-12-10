.program ce4
; A data bit (the JMP_PIN level) picks ~X or ::X. The tool calls both "H" and
; merges the copies when the paths re-join on the same tick; the branch on X
; is then treated as a host decision taken the same way in both copies.
    wait 1 flag 0
    jmp pin, a
    mov x, ~x
    jmp b
a:  mov x, ::x
    nop
b:  jmp x!=y, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
