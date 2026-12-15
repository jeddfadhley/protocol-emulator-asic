; Engine 1. Event 2 carries either header (flag 3) or a pair (flags
; 0 and 1). A gap may be followed by silence, hence the idle timeout.
.program frame
.trap idle
start:
    wait 1 flag 2
    skip flag 3
    jmp error
    clr flag, 3
    set y, 17
    set x, 10
    in x, 4
    set x, 5
    in x, 4
    in null, 8
    mov crc, isr            ; A5 in high byte
boundary:
    wake flag 2
    wait 1 flag 6 timeout
    mov x, x + time
    skip flag 2
    jmp cutoff
    clr flag, 2
    skip !flag 3
    jmp next_header
    set x, 17
    jmp x!=y, emit
    mov isr, null
    jmp first_pair
emit:
    ; The arrival of another cell proves the pending byte is data.
    ; CRC_OUT with polynomial 0x0100 rotates the high byte once per
    ; bit and XORs that bit into its bottom position.
    mov osr, isr
    push
    out null, 7
    set x, 8
feed:
    out null, 1             ; leading zero to rotate once, then bits 7..0
    jmp x--, feed
first_pair:
    mov osr, null
    jmp y--, pair
error:
    set flag, 4
    jmp error
more:
    wait 1 flag 2 timeout
    skip !flag 3
    jmp error
pair:
    ; MSB = H >= L, LSB = MSB XOR near.
    set x, 0
    skip !flag 1
    set x, 1
    skip !flag 0
    mov x, ~x
    in x, 2
    out null, 2
    jmp !osre, more
    mov x, ~time            ; 49 ticks after the 4th falling edge
    jmp boundary
cutoff:
    ; X = final LOW - 49. CRC_X holds -(1000 - 49).
    mov crc, crc swap
    mov x, x + crc
    mov crc, crc swap
    skip !xneg
    jmp error
    jmp idle
next_header:
    set flag, 2             ; leave the next header for start
idle:
    jmp !osre, error        ; partial byte
    set x, 15               ; 17 slots minus at least data and CHECK
    skip x>=y
    jmp error
    in null, 8
    mov x, isr
    mov y, crc
    jmp x!=y, error
    mov isr, ~null          ; end of validated message
    push
.wrap
