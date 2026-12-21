.program guard
; Engine 2. Check one sample every tick while engine 1 processes
; an edge. On the high side, a taken branch hops over the alarm.
.define ERROR 7
    jmp pin, fall
    jmp rise
.wrap_target
rise:
    wait 1 pin 0
    jmp pin, high1
    set flag, ERROR
high1:
    jmp pin, high2
    set flag, ERROR
high2:
    jmp pin, high3
    set flag, ERROR
high3:
    jmp pin, high4
    set flag, ERROR
high4:
    jmp pin, high5
    set flag, ERROR
high5:
    jmp pin, high6
    set flag, ERROR
high6:
    jmp pin, high7
    set flag, ERROR
high7:
    jmp pin, high8
    set flag, ERROR
high8:
    jmp pin, high9
    set flag, ERROR
high9:
    jmp pin, high10
    set flag, ERROR
high10:
    jmp pin, high11
    set flag, ERROR
high11:
    jmp pin, high12
    set flag, ERROR
high12:
    jmp pin, high13
    set flag, ERROR
high13:
    jmp pin, high14
    set flag, ERROR
high14:
    jmp pin, high15
    set flag, ERROR
high15:
    jmp pin, high16
    set flag, ERROR
high16:
    jmp pin, high17
    set flag, ERROR
high17:
    jmp pin, high18
    set flag, ERROR
high18:
    jmp pin, high19
    set flag, ERROR
high19:
    jmp pin, high20
    set flag, ERROR
high20:
    jmp pin, high21
    set flag, ERROR
high21:
    jmp pin, high22
    set flag, ERROR
high22:
    jmp pin, high23
    set flag, ERROR
high23:
    jmp pin, high24
    set flag, ERROR
high24:
    jmp pin, high25
    set flag, ERROR
high25:
    jmp pin, high26
    set flag, ERROR
high26:
    jmp pin, high27
    set flag, ERROR
high27:
    jmp pin, high28
    set flag, ERROR
high28:
    jmp pin, high29
    set flag, ERROR
high29:
    jmp pin, high30
    set flag, ERROR
high30:
fall:
    wait 0 pin 0
; On the low side a taken branch is itself a violation.
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
    jmp pin, bad
.wrap
bad:
    set flag, ERROR
    jmp bad
