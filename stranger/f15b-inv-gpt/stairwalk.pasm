.program stairwalk
; CLKDIV=1. One tick = 2 samples. SET and MOV both drive just Q:P.
    set pins, 2
    set pindirs, 3

.wrap_target
    pull block              ; N, after RAM[1..N] is ready
    mov crc, osr            ; Save N (CRC shifting disabled).
    mov x, osr
    mput mac.mula, x
    set x, 17
    mput mac.mul, x         ; ACC = 17*N
    set y, 0                ; Number of bytes fetched
    set x, 2
    mov isr, x              ; Low bits track the current rest levels.

    set pins, 3     [24]    ; OPEN up, 75 ticks
    nop             [24]
    nop             [24]
    mov pins, isr   [12]    ; Return tick 0, pulse

; Tick numbers here are relative to the previous return edge.
load_byte:
    set x, 1                ; 13
    mov y, y + x            ; 14  Y = k
    mput mac.rd, y  [1]     ; 15  Leave two clocks for the RAM read.
    mget x, mac.rdq         ; 17  X = b_k
    mput mac.mula, y        ; 18
    mput mac.macc, x        ; 19  ACC += k*b_k
    mov osr, x              ; 20
low_byte:
    out null, 8             ; 21  Keep bits 7..0, MSB first.
symbol:
    out x, 1                ; 22  Direction
    skip !xodd              ; 23
    mov x, ~null            ; 24  Expand 0/1 to 00/11.
    mov pins, x     [21]    ; 25  Outbound. Dwell = 22 + 3 ticks.
    out x, 1                ; Path
    skip !xodd
    mov isr, ~isr           ; CROSS swaps the two opposite rest levels.
    mov pins, isr   [7]     ; Return tick 0
    jmp !osre, more         ; 8   More pairs in this byte?
    jmp !y, close           ; 9   Y = 0 while sending K
    mov x, crc              ; 10
    jmp x!=y, load_byte [1] ; 11  Another payload byte?

    set y, 0                ; 13  Switch to K.
    mget osr, mac.acc0      ; 14
    jmp low_byte    [5]     ; 15 -> 21

more:
    jmp symbol      [12]    ; 9 -> 22

close:
    nop             [14]    ; 10 -> 25
    set pins, 0     [24]    ; CLOSE down, 75 ticks
    nop             [24]
    nop             [24]
    set pins, 2             ; Return to original rest, either path.

    set x, 15
gap:
    jmp x--, gap    [24]    ; 16 * 25 ticks = 800 samples
    push block              ; Completion token for the host
.wrap
