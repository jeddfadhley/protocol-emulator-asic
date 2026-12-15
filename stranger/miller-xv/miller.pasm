.program miller
.trap finish

; One tick per clock. X initially holds -236 (half a bit), CRC holds
; -590 (1.25 bits). Keep both constants unchanged throughout capture.
    mov osr, x
.wrap_target
    set y, 1
    mov y, ::y
    mov y, ~y               ; Y = 0x7fff - number of payload bits emitted

    wait 0 edge 0           ; start Z, never emit this zero
    mov x, ~time
    wait 0 edge 0 timeout
    mov x, x + time
    mov x, x + crc
    jmp classify

after_z:
    ; Hold this Z pending. If we time out it was the EOC zero.
    mov x, ~time
    wait 0 edge 0 timeout
    mov x, x + time
    mov x, x + crc
    jmp zero                ; next edge proves the pending zero was data

one:
    ; X always represents a payload one. Emit it immediately.
    set x, 1
    in x, 1
    jmp y--, after_x
after_x:
    mov x, ~time
    wait 0 edge 0 timeout
    mov x, x + time
    mov x, x + crc
    skip !xneg
    jmp one                 ; 1T from X to X
    mov x, x + osr          ; remove half a bit for the intervening Y
zero:
    in null, 1              ; either pending Z or Y between two pauses
    jmp y--, classify
classify:
    ; After a Z (or after adjustment above), 1T means Z, 1.5T means X.
    skip !xneg
    jmp after_z
    jmp one

finish:
    ; Full octets autopush. Always send the remaining 0..7 bits, then
    ; a tagged length word. Both pushes clear the ISR.
    push
    mov isr, ~y
    push
.wrap
