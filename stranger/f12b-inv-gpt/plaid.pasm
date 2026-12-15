.program plaid
.side_set 1
; CLK on side-set, DAT on OUT and SET. One tick = 5 clocks.
; RAM[0] is C. RAM[1..C] are the channels in transmission order.
message:
    pull                  side 0
    mov x, osr            side 0
    set y, 0              side 0
    mput mac.pw, y        side 0
    mput mac.wr, x        side 0
    jmp x--, prepare      side 0    ; enter with C-1

; Preserve the raw value in ISR. CRC_OUT with poly 0x8000 computes
; the XOR of the twelve single-bit OUTs in CRC bit 15.
prepare:
    pull                  side 0
    mov isr, osr          side 0
    out null, 4           side 0
    mov crc, null         side 0
column:
    out null, 1           side 0
    jmp !osre, column     side 0
    mov y, ::crc          side 0
    in y, 1               side 0
    in null, 3            side 0    ; [12 data bits][column parity][000]
    mput mac.wr, isr      side 0
    jmp x--, prepare      side 0

    set y, 12             side 0    ; remaining rows after this one
    set pins, 1           side 0 [4]
    nop                   side 1 [14]
    nop                   side 1 [14]

; Tick offsets start at the previous fall. Y counts down the rows.
row:
    mov crc, null         side 0    ; 0
    set x, 1              side 0    ; 1  read address
    mput mac.pw, x        side 0    ; 2  write address advances on each WR
.wrap_target
channel:
    mput mac.rd, x        side 0    ; 3
    mget osr, mac.rdq     side 0    ; 4
    out pins, 1           side 0 [4] ; 5  also folds the bit into row XOR
    mov isr, osr          side 1    ; 10
    mput mac.wr, isr      side 1    ; 11 save shifted channel for next row
    mov isr, y            side 1    ; 12 save row counter
    set y, 0              side 1    ; 13
    mput mac.rd, y        side 1    ; 14
    mget y, mac.rdq       side 1    ; 15 Y = C
    jmp x!=y, more        side 1 [3] ; 16..19

; Append the complement of the row XOR, including on the parity row.
    mov y, isr            side 0    ; 0
    mov osr, ~crc         side 0 [3] ; 1..4
    out pins, 1           side 0 [4] ; 5
    jmp y--, row          side 1 [9] ; 10..19

    nop                   side 0 [4] ; final fall
    set pins, 0           side 0
    set x, 12             side 0
gap:
    jmp x--, gap          side 0 [15] ; 13 * 16 ticks = 1040 clocks
    push                  side 0    ; completion token
    jmp message           side 0

more:
    set y, 1              side 0    ; 0
    mov x, x + y          side 0    ; 1
    mov y, isr            side 0    ; 2, wrap directly to channel
.wrap
