.program r10_x9
; Judge 3, round 10 (x9): not a hole. The data moves nothing on the model.
; `wake pin` (JMP_PIN) armed on a wait; the pin is one a cancelled constant `mov pins, ~null` drives
    skip xodd
    mov pins, ~null
    wake pin
    wait 1 flag 3
    set pins, 1
h:  jmp h
