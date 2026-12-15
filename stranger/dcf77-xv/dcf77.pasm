.program dcf77
; 5 ms/tick, IN_BASE = 8 (ui_in[0]), both shifters right.
; CRC stepping is off. Use CRC as the index into this jump table.
    jmp seek                ; 0, reset
    jmp hour                ; 1, after minute
    jmp day                 ; 2
    jmp weekday             ; 3
    jmp month               ; 4
    jmp year                ; 5
    jmp parity              ; 6

; Find a continuous low lasting 1.2 s, including on initial acquisition.
parity:
    wait 1 edge 0           ; s58
seek:
    wait 0 pin 0
    wait 1 pin 0 timeout
    jmp seek

.trap start
start:
    wait 1 edge 0           ; s0
    mov crc, null
    set x, 13
special:
    wait 1 edge 0 [29]      ; sample 30 ticks after the detected rise
    in pins, 1
    jmp x--, special
    in null, 2              ; s1..14 now in bits 0..13
    push block

    set x, 4
flags:
    wait 1 edge 0 [29]
    in pins, 1
    jmp x--, flags
    in null, 11             ; s15..19 now in bits 0..4
    push block
    wait 1 edge 0           ; s20

; X = number of data bits minus one, Y = zero padding minus one.
minute:
    set x, 6                ; s21..27
    set y, 8
    jmp field
hour:
    wait 1 edge 0           ; s28
    set x, 5                ; s29..34
    set y, 9
    jmp field
day:
    wait 1 edge 0           ; s35
    set x, 5                ; s36..41
    set y, 9
    jmp field
weekday:
    set x, 2                ; s42..44 (units only)
    set y, 12
    jmp field
month:
    set x, 4                ; s45..49
    set y, 10
    jmp field
year:
    set x, 7                ; s50..57
    set y, 7

field:
    wait 1 edge 0 [29]
    in pins, 1
    jmp x--, field
pad:
    in null, 1
    jmp y--, pad

    mov osr, isr
    out x, 4                ; units
    out y, 4                ; tens
    mov y, y + y
    mov x, x + y            ; add twice the tens
    mov y, y + y
    mov y, y + y
    mov x, x + y            ; add another eight times the tens
    mov isr, x
    push block

    set x, 1
    mov x, x + crc
    mov crc, x
    mov pc, x
