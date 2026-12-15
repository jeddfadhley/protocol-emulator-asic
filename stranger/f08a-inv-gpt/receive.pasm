.program receive
.trap gap

; Engine 1, left shifts. X timestamps the preceding event. Y holds
; the partial 12-bit word. OSR count advances by 4 per octal digit.
; Error flags are sticky. In setup check the initial wire levels.
    in pins, 4
    mov x, isr
    jmp !x, init
    jmp bad
init:
    mov osr, null
idle:
    wake flag 2
    wait 1 flag 0          ; +8 from the first change seen by engine 0
    skip !flag 2
    jmp replay
    set x, 30              ; no lower bound test on the first event
sample:
    in pins, 4             ; +12 inclusive. ISR = previous:current
    set y, 30              ; d >= 42
    skip x>=y
    set flag, 7
    mov y, crc             ; restore partial word
    mput mac.rd, isr       ; XOR table, 8+digit for odd masks, 0 for errors
    mov crc, isr
    mov isr, y
    mov x, ~time           ; +20
    mget y, mac.rdq
    jmp !y, bad
    in y, 3
    mov y, isr
    out null, 4
    jmp !osre, partial
    push
    set y, 0
    mov osr, null
    clr flag, 5
    jmp restore
partial:
    set flag, 5
    jmp restore [3]
restore:
    mov isr, null          ; +32
    in crc, 4
    clr flag, 4
    wait 1 flag 0 timeout  ; +35..+66, including d=58 (TIMEOUT=31)
    mov x, x + time        ; +9 of next event, X = d-12
    mov crc, y
    ; Need the sample on +12, so the branch back takes one tick.
    jmp sample

gap:
    skip !flag 5           ; +67. Reject incomplete four-digit groups
    jmp bad
    mov x, isr
    jmp !x, close          ; all wires must be back at zero
    jmp bad
close:
    mov isr, ~null         ; +71
    push
    mov crc, null
    nop [31]               ; +74..+251
    nop [31]
    nop [31]
    nop [31]
    nop [31]
    nop [17]
    skip !flag 4           ; +252. Earliest legal new flag 4 visible +253
    set flag, 7
    skip !flag 1           ; +254. Must have 250 samples before end
    set flag, 7
    jmp idle
bad:
    set flag, 7
halt:
    jmp halt
replay:
    ljmp check

; Align checksum pass on page 1.
    nop
    nop
; DMA now streams the buffer to TX. Keep one word of lookahead.
; MAC writes the verified message stream over the retired XOR table.
check:
    set y, 3
    mov isr, ~null
    in y, 9                ; 0xfe03 = -509
    mov crc, isr
    set y, 11
    mput mac.mula, y
frame:
    skip txdata
    jmp done
    mov crc, crc swap
    set y, 10
    mov crc, y             ; ten data words left in this frame
    mov crc, crc swap
    set x, 0               ; c
    pull
    mov isr, osr
lookahead:
    pull
    mov y, ~osr
    jmp !y, trailer        ; marker follows the three check digits and close
    mov crc, crc swap
    mov y, crc
    jmp !y, reject
    jmp y--, counted
counted:
    mov crc, y
    mov crc, crc swap
    mput mac.wr, isr       ; output an entire payload word
    mov y, osr
    mov osr, isr
    mov isr, y             ; save lookahead while processing payload
    out null, 4
digit:
    mput mac.mul, x
    out y, 3
    mget x, mac.acc0
    mov x, x + y
    set y, 1
    mov x, x + y           ; 11*c + digit + 1
reduce:
    mov x, x + crc
    skip xneg
    jmp reduce
    mov y, ~crc            ; restore one 509 = 508 + 1
    mov x, x + y
    set y, 1
    mov x, x + y
    jmp !osre, digit
    jmp lookahead
trailer:
    mov osr, isr
    out null, 4
    out y, 9
    jmp x!=y, reject
    mov crc, crc swap
    mov x, crc
    set y, 10
    skip x!=y
    jmp reject             ; missing payload
    mov crc, crc swap
    mov isr, ~null
    mput mac.wr, isr
    jmp frame
reject:
    set flag, 7
done:
    mov isr, ~null
    in null, 1             ; 0xfffe terminates the complete stream
    mput mac.wr, isr [2]
    set flag, 3
stop:
    jmp stop
