.program weave
; Engine 0, IN_BASE = DAT. CRC is a constant 1, except while holding
; the decoded high nibble. Its other half saves the 1 in that case.
; RAM 0..255 decodes a codeword to a nibble or 0xffff.
; RAM 256+m holds the prefix of W(m). Y walks this array, X is its end.
; Flag 0 tells the spacing checker to expect a gap, flag 1 is fatal.

; First sample is held throughout setup. JMP_PIN = CLK.
    jmp pin, bad
    in pins, 1
    mov x, isr
    jmp !x, frame
    jmp bad

.wrap_target
frame:
    mov isr, null
    set x, 3
header:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    jmp x--, header
    mput mac.rd, isr
    mget x, mac.rdq
    skip !xneg
    jmp bad
    mov x, x + crc
    mov isr, x
    push                     ; N
    mov x, x + x
    mov isr, crc
    in null, 8
    mov y, isr               ; 256
    mov x, x + y             ; 256 + 2N
    mput mac.pw, y

; First plane overwrites every prefix before use.
first:
    mov isr, null
    wait 1 gpio 8
    in pins, 1
    mput mac.wr, isr
    mov y, y + crc
    mov isr, null
    wait 0 gpio 8
    in pins, 1
    mput mac.wr, isr
    mov y, y + crc
    jmp x!=y, first

; Six more planes. PW advances on each write. Rewind it for each plane.
    mov osr, null
plane:
    mov isr, crc
    in null, 8
    mov y, isr
    mput mac.pw, y
pair:
    mput mac.rd, y
    mget isr, mac.rdq
    wait 1 gpio 8
    in pins, 1
    mput mac.wr, isr
    mov y, y + crc
    mput mac.rd, y
    mget isr, mac.rdq
    wait 0 gpio 8
    in pins, 1
    mput mac.wr, isr
    mov y, y + crc
    jmp x!=y, pair
    out null, 1
    jmp !osre, plane         ; PULL_THRESH = 6

; Final plane completes both codewords of a byte in order.
    mov isr, crc
    in null, 8
    mov y, isr
    mov osr, x               ; save end pointer
    ljmp last_pair
bad:
    set flag, 1
    jmp bad

; Page 1
last_pair:
    mput mac.rd, y
    mget isr, mac.rdq
    wait 1 gpio 8
    in pins, 1
    mput mac.rd, isr
    mget x, mac.rdq
    skip !xneg
    jmp bad_data
    mov y, y + crc
    mput mac.rd, y
    mov crc, crc swap
    mov crc, x
    mget isr, mac.rdq
    wait 0 gpio 8
    in pins, 1
    mput mac.rd, isr
    mget x, mac.rdq
    skip !xneg
    jmp bad_data
    mov isr, crc
    in x, 4
    push                     ; complete byte
    mov crc, crc swap
    mov y, y + crc
    mov x, osr
    jmp x!=y, last_pair
    set flag, 0
.wrap

bad_data:
    set flag, 1
    jmp bad_data
