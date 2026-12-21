.program check
; TX length of data, then packed bytes in reverse order through the tag.
; Y = ~(7 + weighted sum). Even 7 + 255 * (1+...+16) fits in 16 bits.
.wrap_target
    pull
    out x, 16
    set y, 7
    mov y, ~y
byte:
    mov pins, ~x            ; pins 12..15 hold ~(i-1), all other pins high
    out x, 8
    jmp units
unit:
    mov isr, x              ; save remaining units of this byte
    mov x, ~pins            ; recover i-1
weight:
    jmp y--, counted
counted:
    jmp x--, weight
    mov x, isr
units:
    jmp x--, unit
    mov x, ~pins
    jmp x--, byte

; Count Y down to zero, cycling X from 250 through zero once per 251.
    mov y, ~y
    set x, 4
    mov osr, ~x
    out isr, 8              ; low byte of ~4 = 251
reload:
    mov x, isr
subtract:
    jmp x--, reduce
    jmp reload
reduce:
    jmp y--, subtract
; The residue is 250-X. Subtract X+1 from 251.
    mov y, isr
remove:
    jmp y--, next
next:
    jmp x--, remove
    mov isr, y
    set pins, 8             ; pin 15 high, 14 low for the output branch
    push
    wait 1 flag 3           ; EOF about to start, leave guard time
    set x, 31
settle:
    jmp x--, settle [31]
.wrap
