.program frame
; Engine 2 owns the MAC. Stage tag, data and C in RAM[0..15].
; Only copy a complete, valid record to the DMA output stream.
start:
    set x, 0
    mput mac.pw, x
    mov isr, ~null
    in null, 8              ; multi-bit IN does not step CRC
    mov crc, isr            ; FF00
    mov osr, ~null          ; constant one for IN
    mov isr, null
    in null, 1              ; upper nibble of the tag byte
    in null, 1
    in null, 1
    in null, 1
    set x, 16               ; free staging words
    set y, 1                ; digits remaining after next digit
digit:
    wait 1 flag 4
    skip !flag 7
    jmp finish
    jmp !x, overflow
    skip !flag 6
    in osr, 1
    skip flag 6
    in null, 1
    skip !flag 5
    in osr, 1
    skip flag 5
    in null, 1
    jmp y--, digit
    mput mac.wr, isr
    mov isr, null
    set y, 3
    jmp x--, digit

overflow:
    wait 1 flag 4
    skip flag 7
    jmp overflow
    jmp length_error

finish:
    skip !flag 5
    jmp start
    mov osr, x
    set x, 3
    jmp x!=y, length_error  ; partial byte
    mov x, osr
    set y, 15
    skip x<y                ; at least tag and C
    jmp length_error
    mov y, crc
    jmp !y, valid           ; CRC over the message and C must be zero
    set y, 17
    jmp record_error
length_error:
    set y, 16
record_error:
    mput mac.inc, y
    jmp start

valid:
    mov x, ~x
    set y, 15
    mov x, x + y            ; 14 - free = number of data bytes
    mov isr, x
    push
    set y, 1
    mov osr, y
    set y, 0
copy:
    mput mac.rd, y
    mov y, y + osr
    mget isr, mac.rdq
    push
    jmp x--, copy           ; tag and X data bytes, omit C
.wrap
