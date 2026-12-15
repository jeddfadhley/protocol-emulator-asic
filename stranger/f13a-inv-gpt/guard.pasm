.program guard
; Engine 2. Reject low at power-up or any transition in the first
; 25 clocks after an edge. Sample every clock, even on malformed input.
    jmp pin, armed
bad:
    set flag, 7
    jmp bad
armed:
    ljmp falling

.wrap_target
    wait 1 pin 0
high1:
    jmp pin, high2
    jmp bad
high2:
    jmp pin, high3
    jmp bad
high3:
    jmp pin, high4
    jmp bad
high4:
    jmp pin, high5
    jmp bad
high5:
    jmp pin, high6
    jmp bad
high6:
    jmp pin, high7
    jmp bad
high7:
    jmp pin, high8
    jmp bad
high8:
    jmp pin, high9
    jmp bad
high9:
    jmp pin, high10
    jmp bad
high10:
    jmp pin, high11
    jmp bad
high11:
    jmp pin, high12
    jmp bad
high12:
    jmp pin, high13
    jmp bad
high13:
    jmp pin, high14
    jmp bad
high14:
    jmp pin, high15
    jmp bad
high15:
    jmp pin, high16
    jmp bad
high16:
    jmp pin, high17
    jmp bad
high17:
    jmp pin, high18
    jmp bad
high18:
    jmp pin, high19
    jmp bad
high19:
    jmp pin, high20
    jmp bad
high20:
    jmp pin, high21
    jmp bad
high21:
    jmp pin, high22
    jmp bad
high22:
    jmp pin, high23
    jmp bad
high23:
    jmp pin, high24
    jmp bad
high24:
    jmp pin, high25
    jmp bad
high25:
    jmp pin, falling
    jmp bad
falling:
    wait 0 pin 0
    jmp pin, bad    ; 1
    jmp pin, bad    ; 2
    jmp pin, bad    ; 3
    jmp pin, bad    ; 4
    jmp pin, bad    ; 5
    jmp pin, bad    ; 6
    jmp pin, bad    ; 7
    jmp pin, short_low    ; 8
    jmp pin, short_low    ; 9
    jmp pin, short_low    ; 10
    jmp pin, short_low    ; 11
    jmp pin, short_low    ; 12
    jmp pin, short_low    ; 13
    jmp pin, short_low    ; 14
    jmp pin, short_low    ; 15
    jmp pin, short_low    ; 16
    jmp pin, short_low    ; 17
    jmp pin, short_low    ; 18
    jmp pin, short_low    ; 19
    jmp pin, short_low    ; 20
    jmp pin, short_low    ; 21
    jmp pin, short_low    ; 22
    jmp pin, short_low    ; 23
    jmp pin, short_low    ; 24
    jmp pin, short_low    ; 25
.wrap
short_low:
    set flag, 7
    jmp short_low
