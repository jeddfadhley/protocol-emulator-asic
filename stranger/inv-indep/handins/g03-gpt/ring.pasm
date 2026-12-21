; One copy per wire. Each engine tick is 100 clocks (half a cell).
; Y identifies the wire throughout: 0 LEFT, 1 RIGHT.
.program ring
.wrap_target
    pull
    jmp !y, left

    ; RIGHT rotates the same payload right by four bits. IN_RIGHT
    ; inserts the old low nibble at the top, making B C D A low first.
    mov isr, osr
    in osr, 4
    mov osr, isr
    set flag, 0             ; RIGHT ready
    wait 1 flag 1 [9]       ; completes on LEFT's first start tick
    jmp character           ; 10 + 1 ticks to RIGHT's first start

left:
    wait 1 flag 0           ; consume RIGHT ready
    set flag, 1             ; release RIGHT on the following tick

character:
    set pins, 0             ; start
    set x, 7
bits:
    out pins, 1             ; one LSB per two ticks
    jmp x--, bits
    set pins, 1 [2]         ; stop and one idle cell with the jump
    jmp !osre, character    ; OSR empty after both bytes

    ; From RIGHT's second stop (tick 51) to next LEFT start:
    ; 4 stop/idle ticks + 10 here + 5 to prepare + 3 to synchronize.
    nop [9]
.wrap
