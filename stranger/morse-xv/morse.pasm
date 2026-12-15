; Engine 0, 100 clocks/tick. X starts at 1, Y at 600 (two nominal units).
; Each tree index starts with a 1, then a 0 per dot and a 1 per dash.
.program morse
.trap gap

    mov osr, x              ; keep the initial 1 for reuse
first:
    wait 1 pin 0            ; untimed wait at startup or between words
letter:
    mov isr, osr
mark:
    mov x, ~time
    wait 0 pin 0
    mov x, x + time         ; elapsed ticks minus one
    skip x>=y
    in null, 1              ; dot
    skip x<y
    in osr, 1               ; dash
    wait 1 pin 0 timeout    ; another mark within this letter?
    jmp mark

gap:
    mov x, isr
    jmp !x, word            ; PUSH cleared ISR before the second wait
    mput mac.rd, isr        ; tree index -> Unicode code point
    mget x, mac.rdq
    jmp !x, first           ; start and end signals have no payload
    mov isr, x
    push block
    wait 1 pin 0 timeout    ; another letter within this word?
    jmp letter

word:
    push block              ; zero terminates a word
    jmp first
