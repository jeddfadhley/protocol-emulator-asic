.program squish
    set pindirs, 1          ; drive DATA at its reset level (low)

idle:
    pull                    ; byte count, replacing any odd-byte padding
    out isr, 16
    in null, 3              ; ISR = remaining payload bits
    pull                    ; have the first payload word before starting

    set x, 7
gap:
    jmp x--, gap     [31]   ; 8 * 32 clocks of stillness even with a full FIFO
    mov pins, ~pins  [29]   ; opening flip, 30 clocks to center
center:
    set x, 4         [3]    ; reference or snap, n = 8 + X = 12

; Every path that starts a symbol reaches duration 34 clocks after its flip.
; The copy and loop add 1 + 5 * (X + 1), for exactly 5 * (8 + X) total.
.wrap_target
duration:
    mov y, x
units:
    jmp y--, units   [4]
    mov pins, ~pins  [22]   ; end this symbol. Loopback reads the driven bit.

; Check both walls before testing for end of payload, including on the last bit.
    jmp !x, lower
    set y, 8
    jmp x!=y, interior
    jmp center       [3]    ; upper wall, 23 + 3 + 4 clocks to center
lower:
    jmp center       [5]    ; lower wall, 23 + 1 + 6 clocks to center

interior:
    mov y, isr
    jmp y--, data
    jmp idle                ; the preceding flip closed the message
data:
    mov isr, y
    out y, 1                ; MSB first, autopull every 16 bits
    jmp y--, longer         ; test the bit, Y is disposable
    jmp x--, duration [2]   ; zero, X was in 1..7
longer:
    mov x, ~x               ; one, increment via ~(~X - 1)
    jmp x--, inverted
inverted:
    mov x, ~x
.wrap
