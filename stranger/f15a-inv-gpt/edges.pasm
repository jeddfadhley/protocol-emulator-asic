; Engine 0. One tick per sample. Numbers with + below are ticks from
; the WAIT that saw the synchronized change. No FIFO or memory traffic.
.program edges
.define DATA 0
.define B 1
.define END 2
.define TURN 3
.define RISE 4
.define ACTIVE 5
.define ERROR 6
.trap gap

    mov osr, y              ; constant -48 from setup
    jmp pin, failed         ; initial level must be low
    jmp start

; WAIT times out on +394. Check the last direction, then watch the
; remaining low ticks individually. A rise on +400 is a fresh START.
gap:
    jmp !y, even            ; +395
    jmp failed
even:
    set flag, END           ; +396
    jmp pin, failed
    jmp pin, failed
    jmp pin, failed
start:
    wait 1 pin 0
    clr flag, TURN
    mov isr, ~time          ; +2, same timestamp as all subsequent edges
    set flag, ACTIVE
    jmp rearm [18]          ; +4 -> +23

rearm:
    mov x, isr              ; +23
    set y, 0
    skip !pin
    set y, 1                ; last level in case of timeout
    wait any edge 0 timeout ; +27, TIMEOUT = 367
    mov x, x + time         ; +1, X = interval - 2, even across TIME wrap
    mov isr, ~time
    mov x, x + crc          ; +3, constant -40 gives interval - 42
    set y, 17
    skip x>=y               ; unsigned, so underflow also misses the window
    jmp turn                ; +6, 42..58
    mov x, x + osr
    set y, 21
    skip x>=y
    jmp short_data          ; +10, 90..110
    mov x, x + osr
    set y, 25
    skip x<y                ; 138..162
    jmp failed              ; +14
    set flag, B
    jmp symbol
short_data:
    clr flag, B [5]         ; +11 -> +17
symbol:
    clr flag, TURN          ; +17
    clr flag, RISE
    skip !pin
    set flag, RISE
    set flag, DATA          ; +21, both bits stable until next DATA
    jmp rearm               ; +22 -> +23

turn:
    skip !flag TURN         ; +7
    jmp failed
    set flag, TURN
    jmp rearm [12]          ; +10 -> +23

failed:
    set flag, ERROR
    jmp failed
