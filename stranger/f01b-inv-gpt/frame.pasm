; Engine 1. READY is consumed by WAIT, LONG stays stable for inspection.
.program frame
.define READY 0
.define LONG 1
.define NEED_GAP 2
.define FRAME_ERROR 6

start:
    mov osr, ~null          ; constant one bit for IN
    mov crc, osr
    wait 1 flag READY       ; START = LLSS
    skip flag LONG
    jmp bad
    wait 1 flag READY
    skip flag LONG
    jmp bad
    wait 1 flag READY
    skip !flag LONG
    jmp bad
    wait 1 flag READY
    skip !flag LONG
    jmp bad
    set y, 9                ; word slots left, including CRC
word:
    set x, 7                ; eight pairs per word
group:
    wait 1 flag READY
    skip flag LONG
    jmp first_short
    wait 1 flag READY       ; LS -> 0
    skip !flag LONG
    jmp bad
    push iffull             ; only now is the previous word known to be data
    in null, 1
    jmp second
first_short:
    wait 1 flag READY       ; SL -> 1, SS -> possible END
    skip flag LONG
    jmp ending
    push iffull
    in osr, 1
second:
    wait 1 flag READY
    skip flag LONG
    jmp third_short
    in osr, 1               ; LS -> 1
    wait 1 flag READY
    skip !flag LONG
    jmp bad
    jmp pair
third_short:
    in null, 1              ; SL -> 0
    wait 1 flag READY
    skip flag LONG
    jmp bad
pair:
    jmp x--, group
    jmp y--, word
    jmp bad
ending:
    wait 1 flag READY       ; SSL
    skip flag LONG
    jmp bad
    set flag, NEED_GAP
    skip x>=y               ; at a word boundary require Y <= 7 (at least two words)
    jmp bad
    mov osr, y
    set y, 7
    jmp x!=y, bad           ; partial word
    mov x, crc
    jmp !x, valid           ; CRC including transmitted CRC must be zero
bad:
    set flag, FRAME_ERROR
stop:
    jmp stop
valid:
    mov x, ~osr
    set y, 9
    mov y, y + x            ; payload count = 9 - Y_saved - 1
    mov isr, y              ; overwrite the held CRC
    wait 0 flag NEED_GAP
    push                    ; append count after payload for host
.wrap
