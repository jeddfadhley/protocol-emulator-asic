.program pdi
; IN_BASE = JMP_PIN = DATA (9). Both shifters go right. No autopush.
.define CLK 8
.define BODY 0       ; reading a field, otherwise reading an instruction
.define ADDR 1       ; address field precedes the data item
.define COUNT 2      ; field is a REPEAT operand
.define HALF 3       ; first byte of an unfinished word in ISR[15:8]
.define WIDE 4       ; saved low half of a 3- or 4-byte count
.define INDIRECT 5   ; include repeat counter in this LD/ST header

; Page 0. Y counts bytes left after this one. OSR holds item size - 1.
; With CRC stepping disabled, V:H are the low:high halves of the number
; of additional items. Both start at zero and return to zero after use.
character:
    wait 0 gpio CLK
    wait 1 gpio CLK
    jmp pin, character     ; high = idle or stop, low = start
    set x, 7
bit:
    wait 0 gpio CLK
    wait 1 gpio CLK
    in pins, 1
    jmp x--, bit
    wait 0 gpio CLK
    wait 1 gpio CLK        ; parity
    wait 0 gpio CLK
    wait 1 gpio CLK        ; first stop, second can pass during processing

    skip flag BODY
    jmp header
    jmp y--, more
    skip flag HALF
    in null, 8             ; align a trailing single byte, zero fill
    clr flag, HALF
    skip !flag COUNT
    jmp count_end
    push
    skip flag ADDR
    jmp item_end
    clr flag, ADDR
next_item:
    mov y, osr
    jmp character

more:
    skip flag HALF
    jmp first_byte
    clr flag, HALF
    skip !flag COUNT
    jmp count_low
emit:
    push
    jmp character
first_byte:
    set flag, HALF
    jmp character

count_low:
    mov crc, isr
    mov crc, crc swap
    set flag, WIDE
    jmp emit
count_end:
    mov crc, isr
    skip !flag WIDE
    mov crc, crc swap
    clr flag, WIDE
    clr flag, COUNT
    push
    jmp done

item_end:
    mov x, crc
    jmp x--, store_low
    mov crc, crc swap      ; low was 0, check high
    mov x, crc
    jmp x--, borrow
done:
    clr flag, BODY
    jmp character
borrow:
    mov crc, x
    mov crc, crc swap
    mov x, ~null
store_low:
    mov crc, x
    jmp next_item

header:
    set flag, BODY
    in null, 8
    mov osr, isr
    out null, 5
    page 1
    out pc, 3              ; dispatch on opcode, preserving ISR

; Page 1. The eight jump targets must start at word 64.
dispatch:
    jmp direct             ; LDS
    jmp indirect           ; LD
    jmp direct             ; STS
    jmp indirect           ; ST
    jmp control            ; LDCS
    jmp repeat             ; REPEAT
    jmp control            ; STCS
    jmp key                ; KEY

direct:
    set flag, ADDR
    mov osr, isr
    out null, 2
    out y, 2
    set x, 1
    mov y, y + x           ; address byte count
    jmp sized
indirect:
    set flag, INDIRECT
    jmp no_address
repeat:
    set flag, COUNT
no_address:
    set y, 0
sized:
    mov osr, isr
    out x, 2
    jmp pack
control:
    set y, 0
    set x, 0
    jmp pack
key:
    set y, 0
    set x, 7
pack:
    mov osr, x             ; save item size - 1 across address and repeats
    set x, 1
    mov x, x + osr
    in isr, 8
    in x, 4
    in y, 4                ; [15:12] asize, [11:8] dsize, [7:0] instruction
    push
    skip !flag INDIRECT
    jmp send_counter
body_start:
    jmp y--, field_ready
    mov y, osr
field_ready:
    ljmp character

send_counter:
    clr flag, INDIRECT
    mov isr, crc
    push
    mov crc, crc swap
    mov isr, crc
    push
    mov crc, crc swap
    jmp body_start
