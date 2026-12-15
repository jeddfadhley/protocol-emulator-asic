.program runs
; Engine 0. OSR = +30, CRC = -60, CRC_X = -219, Y counts down from 5.
; Flag 0 hands off a complete row to engine 1. Flag 1 means gap due.
; Flag 2 means receiving, flag 7 latches errors.
.trap gap
    set x, 30
    mov osr, x
    ljmp idle

; Numbers are clocks relative to the last edge seen by WAIT. The any-edge
; wait arms on clock 25. Engine 2 watches clocks 1 through 25.
stamp:
    mov x, ~time             ; 24
    wait any edge 0 timeout  ; 25 ... 289
    mov x, x + time          ; 1   n - 24
    jmp x--, classify        ; 2   n - 25
classify:
    mov x, x + crc           ; 3   n - 85
    jmp !x, bad
    skip xneg
    jmp upper                ; 6

    mov x, x + osr           ; 7   n - 55
    jmp !x, bad
    skip xneg
    jmp one                  ; 10
    set x, 0 [4]             ; 11
    jmp emit                 ; 16
one:
    set x, 1 [4]
    jmp emit
upper:
    mov x, x + crc           ; 7   n - 145
    jmp !x, bad
    skip xneg
    jmp four                 ; 10
    mov x, x + osr           ; 11  n - 115
    jmp !x, bad
    skip xneg
    jmp three                ; 14
    set x, 2
    jmp emit
three:
    set x, 3
    jmp emit
four:
    mov x, ~x                ; 11
    mov x, x + osr           ; 12  174 - n
    skip !xneg
    jmp bad
    set x, 4
    jmp emit
emit:
    in x, 16                 ; 17  autopush, DMA0 to 128-word ring
    jmp y--, more            ; 18
    push                     ; 19  pad to eight words
    push
    set flag, 0              ; 21
    set y, 5
    jmp stamp                ; 23
more:
    jmp stamp [4]            ; 19
bad:
    set flag, 7
    jmp bad

; TIMEOUT=264. A symbol wait that never sees an edge traps at 289.
; Engine 1 must be expecting the gap and we must be at a block boundary.
; Any fall in clocks 290..299 must still be low at 299 or trip engine 2.
gap:
    skip flag 1              ; 290
    jmp bad
    set x, 5
    jmp x!=y, bad
    clr flag, 2              ; 294  end-of-capture marker (see handin.py)
    clr flag, 1 [3]          ; 295
    jmp pin, idle            ; 299
    jmp bad
idle:
    wait 0 pin 0             ; first falling edge, including gap exactly 300
    mov x, ~time             ; 1
    set flag, 2 [17]         ; 2
    wait 1 pin 0 timeout     ; 20 ... 284
    mov x, x + time          ; 1   n - 1
    mov crc, crc swap
    mov x, x + crc           ; 3   n - 220
    mov crc, crc swap
    skip !xneg               ; 5
    jmp bad_start
    set y, 31
    mov y, y + y
    jmp y--, limit
limit:
    skip x<y                 ; 10  n - 220 < 61
    jmp bad_start
    set y, 5 [9]             ; 12
    ljmp stamp               ; 22,23
bad_start:
    set flag, 7
    jmp bad_start
