.program squish
; Engine 0, one clock per tick. Loopback lets each MOV invert DATA.
; ISR = remaining payload bits. OSR = payload, MSB first, autopull at 16.
; Y = symbol length in units minus 4. X is scratch.

message:
    pull                      ; byte count, even if OSR still holds padding
    mov isr, osr
    in null, 3                ; multiply count by 8
    pull                      ; have data in hand before starting

    mov pins, ~pins [3]       ; first flip, reference takes the snap path
low_wall:
    nop [2]                   ; join high wall at +7 clocks from flip
snap:
    set y, 8 [6]              ; reference or snap, length 12

; All paths arrive here 14 clocks after the preceding flip.
duration:
    mov x, y
units:
    jmp x--, units [4]        ; 14 + 1 + 5*(Y+1) = 5*(Y+4)
    mov pins, ~pins           ; finish symbol, start counting from this flip

; Test walls before bit count so even a final wall gets its snap.
    set x, 4
    skip x!=y
    jmp low_wall              ; length 8, taken to +4
    set x, 12
    skip x!=y
    jmp snap                  ; length 16, taken to +7

    mov x, isr
    jmp x--, bit              ; branch on pre-decrement count
    set x, 7                  ; closing flip already sent
idle:
    jmp x--, idle [31]        ; at least 256 clocks of quiet
    jmp message

bit:
    mov isr, x                ; +9
    out x, 1                  ; +10
    jmp !x, shorter
    mov y, y + x              ; X = 1
    jmp duration
shorter:
    jmp y--, duration [1]     ; Y >= 5 here, always taken
