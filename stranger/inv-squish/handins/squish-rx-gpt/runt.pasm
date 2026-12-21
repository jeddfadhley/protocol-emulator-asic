; Check every sample while the symbol engine is away from WAIT.
; A legal run outlasts 34 tests, so the trap chooses the next
; polarity at +35. The symbol engine itself sees edges from +35 on.
.program runt
.trap choose
.define ERROR 7

choose:
    jmp pin, high
low:
    wait 1 pin 0
    wait 0 pin 0 timeout
    jmp bad
high:
    wait 0 pin 0
    wait 1 pin 0 timeout
bad:
    set flag, ERROR
    jmp bad
