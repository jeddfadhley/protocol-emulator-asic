; Engine 1. A completed burst is flags 3:0 with strobe 4.
; Under CRC_OUT with polynomial 0x0100 each OUT of one bit rotates
; the top byte left and XORs the input into the rotated low bit.
; Feed 0 before each byte, then its 8 bits. Compare with the pending byte.
.program frame
    ljmp start

error:
    set flag, 7
    jmp error

; X=1, Y=7 minus bits already accumulated, ISR=partial byte.
symbol:
    wait 1 flag 4
    skip !flag 3
    jmp marker
bit2:
    skip flag 2
    in null, 1
    skip !flag 2
    in x, 1
    clr flag, 2
    jmp y--, bit1
    set y, 2
    jmp byte
bit1:
    skip flag 1
    in null, 1
    skip !flag 1
    in x, 1
    clr flag, 1
    jmp y--, bit0
    set y, 1
    jmp byte
bit0:
    skip flag 0
    in null, 1
    skip !flag 0
    in x, 1
    clr flag, 0
    jmp y--, symbol
    set y, 0

; Keep one byte in OSR so the check byte never reaches the host.
; CRC_X holds minus the number of complete bytes. Y identifies
; which bit of this symbol to handle after the byte.
byte:
    mov crc, crc swap
    mov x, crc
    jmp x--, previous
    mov crc, x                  ; first byte, no preceding payload yet
    mov crc, crc swap
    jmp hold
previous:
    mov crc, x
    mov crc, crc swap
    mov x, isr
    mov isr, osr
    push
    out null, 1                 ; leading zero rotates c
    out null, 7                 ; no CRC step for n != 1
feed:
    out null, 1
    jmp !osre, feed
    mov isr, x
hold:
    mov osr, isr
    mov isr, null
    set x, 1
    jmp !y, next
    jmp y--, more
more:
    jmp !y, last
    set y, 7
    jmp bit1
last:
    set y, 7
    jmp bit0
next:
    set y, 7
    jmp symbol

; A 5-pulse burst before another burst in the group is illegal
; here. Only a strobe during the boundary (flag 5 low) can end it.
marker:
    skip !flag 5
    jmp error
    clr flag, 3
    mov x, isr
    ljmp !x, padding
    ljmp error
padding:
    set x, 5
    skip x<y
    jmp x!=y, reject

    mov isr, osr
    in null, 8
    mov y, isr
    mov x, crc
    jmp x!=y, reject
length:
    mov crc, crc swap
    mov x, ~crc                 ; K-1 is the payload length
    jmp !x, reject
    set y, 15
    skip x<y
    jmp x!=y, reject
    mov isr, ~null
    push                        ; validated end of message

start:
    wake txdata
    wait 1 flag 4
    skip !txdata
    jmp finish
    skip flag 3
    jmp reject
    skip flag 0
    jmp reject
    clr flag, 3
    clr flag, 0
    mov crc, null
    mov crc, crc swap
    set x, 22
    mov isr, x
    set x, 2
    in x, 2
    in null, 8                  ; (22 * 4 + 2) << 8 = 0x5A00
    mov crc, isr
    mov isr, null
    set x, 1
    set y, 7
    ljmp symbol

reject:
    set flag, 7
    jmp reject
finish:
    jmp pin, reject
    jmp finish
