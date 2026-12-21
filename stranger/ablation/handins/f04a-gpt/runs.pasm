.program runs
; DATA on pin 8. Flag 4 starts the checker, 0:1 carry a pair (MSB
; first), 2 strobes it, 3 marks an end instead. 5 aborts the checker,
; 6 is sticky invalid, 7 requests recovery from another engine.
    jmp pin, failed
start:
    wait 1 pin 0
    set flag, 4
    mov x, ~time
opened:
    mov isr, null
    wake flag 7
    wait 0 pin 0
    mov x, x + time
    mov osr, ~time
    ; X = n - 2. Subtract another 185. Unsigned < 27 tests 187..213.
    set y, 23
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, ~y
    mov x, x + y
    set y, 27
    skip x<y
    jmp failed
    mov x, osr
    wake flag 7
    wait 1 pin 0
    mov x, x + time
    mov osr, ~time
    set y, 23
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, ~y
    mov x, x + y
    set y, 27
    skip x<y
    jmp failed
    ljmp body
failed:
    ljmp recover

; PAD
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
body:
    mov x, osr
    wake flag 7
    wait any edge 0
    mov x, x + time
    mov osr, ~time
    ; Bias by -41. Lower endpoints are now 0,48,96,144.
    set y, 20
    mov y, y + y
    mov y, ~y
    mov x, x + y
    set y, 15
    skip x>=y
    jmp zero
    set y, 23
    mov y, ~y
    mov x, x + y
    mov x, x + y
    set y, 19
    skip x>=y
    jmp one
    set y, 23
    mov y, ~y
    mov x, x + y
    mov x, x + y
    set y, 23
    skip x>=y
    jmp two
    set y, 23
    mov y, ~y
    mov x, x + y
    mov x, x + y
    set y, 27
    skip x<y
    jmp bad
    ljmp long_run
bad:
    ljmp recover
; Equalize the strobe at tick 28 from the end of the run (or stuff).
zero:
    set x, 0 [14]
    clr flag, 0
    clr flag, 1
    jmp emit
one:
    set x, 1 [7]
    clr flag, 0
    set flag, 1
    jmp emit
two:
    set flag, 0
    clr flag, 1
    set x, 2
    jmp emit
three:
    set flag, 0
    set flag, 1
    set x, 3
emit:
    set flag, 2
    in x, 2
    jmp body

; PAD
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
long_run:
    mov x, osr
    wake flag 7
    wait any edge 0
    mov x, x + time
    mov osr, ~time
    set y, 20
    mov y, y + y
    mov y, ~y
    mov x, x + y
    set y, 15
    skip x>=y
    jmp stuffed
    ; X = n - 43. Subtract 144 to check for the other long.
    set y, 17
    mov y, ~y
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov x, x + y
    set y, 27
    skip x<y
    jmp malformed
    jmp pin, tail
    ; Closing high. Match the tail path's delay to the idle entry.
    ljmp idle
stuffed:
    ljmp three [13]
malformed:
    ljmp recover
tail:
    mov x, osr
    wake flag 7
    wait 0 pin 0
    mov x, x + time
    mov osr, ~time
    set y, 20
    mov y, y + y
    mov y, ~y
    mov x, x + y
    set y, 15
    skip x<y
    jmp malformed
    ljmp idle [10]

; PAD
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
idle:
    ; t=22 after the last falling edge (t=10+2+10 for tail).
    ; Always flush one extra word, with the check byte or empty.
    push
    set flag, 3
    set flag, 2
    ; Poll low through t=599. Guard catches any short pulse between polls.
    set y, 25 [1]
check_low:
    jmp pin, fault
    jmp y--, check_low [20]
    jmp pin, fault
    wait 1 pin 0
    set flag, 4
    mov x, ~time
    ljmp opened
fault:
    jmp recover

recover:
    set flag, 6
    set flag, 5
    clr flag, 3
    set flag, 2
    ; Search for idle before trying to acquire a new frame.
resync:
    wait 0 pin 0
    clr flag, 7
    set y, 26
quiet:
    jmp pin, resync
    jmp y--, quiet [20]
    skip !flag 7
    jmp resync
    jmp pin, resync
    wait 1 pin 0
    set flag, 4
    mov x, ~time
    ljmp opened
