.program crosshatch
; One word per tile, top left in bit 15. Build a list of bits in RAM
; starting at 0, then clock it out. CRC is scratch until the first IN.
.wrap_target
    pull
    mov crc, osr
    set x, 0
    mput mac.pw, x

; Four row flags.
rows:
    out x, 4
    set y, 0
    jmp !x, row_bit
    set y, 1
row_bit:
    mput mac.wr, y
    jmp !osre, rows

; Flags 0..3 are the column map. Flags 4..7 will track columns
; with a one in an earlier row during the subsequent pixel pass.
    clr flag, 0
    clr flag, 1
    clr flag, 2
    clr flag, 3
    clr flag, 4
    clr flag, 5
    clr flag, 6
    clr flag, 7
    mov osr, crc
columns:
    out x, 1
    skip !xodd
    set flag, 0
    out x, 1
    skip !xodd
    set flag, 1
    out x, 1
    skip !xodd
    set flag, 2
    out x, 1
    skip !xodd
    set flag, 3
    jmp !osre, columns

; Append the map left to right. Keep the weight of the last
; present column in ISR. It is used only for nonempty rows.
    set x, 0
    skip !flag 0
    set x, 1
    mput mac.wr, x
    skip !flag 0
    set y, 8

    set x, 0
    skip !flag 1
    set x, 1
    mput mac.wr, x
    skip !flag 1
    set y, 4

    set x, 0
    skip !flag 2
    set x, 1
    mput mac.wr, x
    skip !flag 2
    set y, 2

    set x, 0
    skip !flag 3
    set x, 1
    mput mac.wr, x
    skip !flag 3
    set y, 1
    mov isr, y

; CRC holds the remaining rows, left justified. Stop when no ones remain.
next_row:
    mov osr, crc
    out x, 4
    mov crc, osr
    ljmp !x, row_end
    mov osr, x
    out null, 12
    mov y, isr

; Y = 0 if the row consists solely of the rightmost flagged bit.
; Its only one is inferred, even on the last row. Otherwise Y = 1
; for an ordinary row and 2 for the last nonempty row.
    jmp x!=y, check_last
    set y, 0
    jmp pixels
check_last:
    mov y, crc
    jmp !y, last
    set y, 1
    jmp pixels
last:
    set y, 2

; For a flagged column, zero is always literal. A one is inferred
; if Y=0 or if the column is unseen and X!=Y (i.e. Y=2).
; Mark every one, including inferred ones, before moving on.
pixels:
    out x, 1
    skip flag 0
    jmp col1
    jmp !x, write0
    jmp !y, seen0
    skip flag 4
    jmp x!=y, seen0
write0:
    mput mac.wr, x
    jmp !x, col1
seen0:
    set flag, 4
col1:
    out x, 1
    skip flag 1
    jmp col2
    jmp !x, write1
    jmp !y, seen1
    skip flag 5
    jmp x!=y, seen1
write1:
    mput mac.wr, x
    jmp !x, col2
seen1:
    set flag, 5
col2:
    out x, 1
    skip flag 2
    jmp col3
    jmp !x, write2
    jmp !y, seen2
    skip flag 6
    jmp x!=y, seen2
write2:
    mput mac.wr, x
    jmp !x, col3
seen2:
    set flag, 6
col3:
    out x, 1
    skip flag 3
    jmp row_end
    jmp !x, write3
    jmp !y, seen3
    skip flag 7
    jmp x!=y, seen3
write3:
    mput mac.wr, x
    jmp !x, row_end
seen3:
    set flag, 7
row_end:
    mov y, crc
    jmp !y, ready
    ljmp next_row

ready:
    mov x, ~null
    mput mac.wr, x          ; negative end marker
    mov crc, null
    set y, 0
    ljmp fetch

; 5 clocks per tick. CLK rises at tick 10, falls at 30.
bit:
    mov pins, x [8]
    in x, 1                ; CRC[15] ^= bit
    set pins, 1 [19]
    set pins, 0
    set x, 1
    mov y, y + x
fetch:
    mput mac.rd, y
    mget x, mac.rdq
    skip !xneg
    jmp parity
    ljmp bit [1]           ; PAGE + JMP with one delay = 3 ticks
parity:
    mov osr, crc [2]
    out pins, 1 [9]
    set pins, 1 [19]
    set pins, 0 [9]
    mov pins, null
    set x, 19
idle:
    jmp x--, idle [19]     ; 20 * 20 ticks of idle before next pull
.wrap
