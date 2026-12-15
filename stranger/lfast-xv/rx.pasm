.program lfast_rx
; One tick per clock. Times are relative to the synchronized rising edge.
start:
    set x, 15
    wait 1 edge 0
sync:
    nop                [3]
    in pins, 1              ; 5, 15, ... 155
    jmp x--, sync      [4]
    mov x, isr              ; 161
    mov y, crc              ; constant 0xA84B, CRC updates disabled
    jmp x!=y, start
    set x, 4                ; five header bits after the size
    in pins, 1         [9]  ; 165
    in pins, 1         [9]  ; 175
    in pins, 1              ; 185
    mov pc, isr             ; low six bits = 011 (end of sync) then size

header:
    mov isr, y         [1]  ; 192, replace size code with actual byte count
    jmp sample
more_bits:
    nop                [4]
sample:
    in pins, 1              ; 195..235 for channel and CTS, then payload
    jmp x--, more_bits [3]
    push block              ; length:channel:CTS or one zero-extended byte
    jmp y--, next_byte      ; Y counts payload bytes still to start
    wait 0 pin 0            ; stop and idle are low
    jmp start
next_byte:
    set x, 7           [1]
    jmp sample              ; first bit 10 ticks after previous last bit

; PC 24..31. Every path takes five ticks from here to header (187..191).
sizes:
    jmp len1
    jmp len4
    jmp len8
    jmp len12
    jmp len16
    jmp len32
    jmp len64
    jmp len36
len1:
    set y, 1
    jmp header         [2]
len4:
    set y, 4
    jmp header         [2]
len8:
    set y, 8
    jmp header         [2]
len12:
    set y, 12
    jmp header         [2]
len16:
    set y, 16
    jmp header         [2]
len32:
    set y, 16
    jmp double
len64:
    set y, 16
    mov y, y + y
double:
    mov y, y + y
    jmp header
len36:
    set y, 18
    jmp double
