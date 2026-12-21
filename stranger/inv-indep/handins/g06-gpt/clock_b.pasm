.program clock_b
.trap timed_out
    set x, 16
    wait 1 flag 0
    nop
first:
    wake flag 1
    wait 1 gpio 9
    in time, 16
    skip !flag 1
    jmp finished
    push
    jmp !x, bad
    mov crc, null
    in pins, 1
    mov y, isr
    jmp !y, zero_b
    jmp bad
zero_b:
    mov osr, isr
    set y, 4
more_b:
    wait 0 gpio 9 timeout
    in time, 16
    push
    wait 1 gpio 9 timeout
    in time, 16
    push
    mov isr, osr
    in pins, 1
    mov osr, isr
    jmp y--, more_b
    mov y, crc
    jmp !y, even
bad:
    set flag, 2
    jmp bad
even:
    wait 0 gpio 9 timeout
    in time, 16
    push
    mov isr, osr
    push
    jmp x--, watch_gap
watch_gap:
    ; The last B fall precedes the last A fall by about 150 clocks.
    ; Keep watching B throughout both waits for A via JMP_PIN.
    wake !pin
    wait 1 gpio 9 timeout
    jmp pin, bad
    out null, 16                ; only the gap timeout has OSR empty
    wake pin
    wait 1 gpio 9 timeout
    skip pin
    jmp bad
    jmp first
timed_out:
    jmp !osre, bad
    skip flag 1                 ; the capture may have ended in this wait
    set flag, 6                 ; safe to saturate the A gap
    jmp first

finished:
    wait 1 flag 3               ; A has passed the MAC
    set y, 4
    mput mac.rd, y
    mget y, mac.rdq
    jmp x!=y, bad
    mov x, ~x
    set y, 17
    mov x, x + y                ; frame count
    set y, 5
    mput mac.pw, y
    mput mac.wr, x
    set y, 21
    mov isr, y
    set y, 7
    in y, 3                     ; 175, before the results
    mput mac.pw, isr
    mput mac.wr, x
    set y, 13
    mput mac.pw, y
    set y, 0
    mput mac.wr, y              ; frame index
    ljmp row

; The two pointers are 228 + 22*i and 572 + 13*i.
row:
    set x, 13
    mput mac.rd, x
    set x, 5
    mget y, mac.rdq
    mput mac.rd, x
    mget x, mac.rdq
    ljmp x!=y, pack
    ljmp prepare
pack:
    mput mac.mula, y
    set x, 22
    mput mac.mul, x
    set x, 28
    mov isr, x
    set x, 4
    in x, 3
    mget x, mac.acc0
    mov x, x + isr
    mput mac.rd, x
    mget isr, mac.rdq
    in null, 7                  ; a6..a3 s a2..a0 pA at the top
    mov crc, isr
    mov osr, isr
    set x, 13
    mput mac.mul, x
    set x, 17
    mov isr, x
    set x, 28
    in x, 5
    mget x, mac.acc0
    mov x, x + isr
    mput mac.rd, x
    mget isr, mac.rdq
    in null, 11                 ; b2 b1 s b0 pB at the top
    mov crc, crc swap
    mov crc, isr

    mov isr, null
    out x, 4
    in x, 4
    out y, 1                    ; A's s
    out x, 3
    in x, 3
    mov osr, crc
    out x, 2
    in x, 2
    out x, 1
    ljmp x!=y, bad
    out x, 1
    in x, 1
    in y, 1
    set x, 13
    mput mac.rd, x
    set x, 22
    mov osr, isr
    mov isr, x
    in null, 3
    mget y, mac.rdq
    mov y, y + isr
    mput mac.pw, y
    mov isr, osr
    mput mac.wr, isr            ; RAM[176+i] = aaaaaaa bbb s
stream:
    mov crc, crc swap
    mov osr, crc
    ; Fetch B again (the one-bit INs changed the parity register).
    set x, 13
    mput mac.mul, x
    set x, 17
    mov isr, x
    set x, 28
    in x, 5
    mget x, mac.acc0
    mov x, x + isr
    mput mac.rd, x
    mget isr, mac.rdq
    in null, 11
    mov y, isr
    mov isr, null

    ; Alternate OSR between A and B in D setting order.
    out x, 1
    in x, 1                     ; a6
    mov x, osr
    mov osr, y
    out y, 1
    in y, 1                     ; b2
    mov y, osr
    mov osr, x
    out x, 2
    in x, 2                     ; a5 a4
    mov x, osr
    mov osr, y
    out y, 1
    in y, 1                     ; b1
    out null, 1                 ; shared s already checked
    mov y, osr
    mov osr, x
    out x, 3
    in x, 3                     ; a3 s a2
    mov x, osr
    mov osr, y
    out y, 1
    in y, 1                     ; b0
    mov y, osr
    mov osr, x
    out x, 2
    in x, 2                     ; a1 a0
    mov x, osr
    mov osr, y
    out y, 1
    in y, 1                     ; pB
    mov osr, x
    out x, 1
    in x, 1                     ; pA
    in null, 3                  ; reset D, then two padding bits
    mov osr, isr
    mov isr, null
    set y, 0
transitions:
    out x, 1
    ljmp x!=y, change
    in null, 1
    ljmp next_bit
change:
    mov y, x
    set x, 1
    in x, 1
next_bit:
    ljmp !osre, transitions
    in null, 2
    set x, 13
    mput mac.rd, x
    mov osr, isr
    set x, 24
    mov isr, x
    in null, 3
    mget y, mac.rdq
    mov y, y + isr
    mput mac.pw, y
    mov isr, osr
    mput mac.wr, isr            ; RAM[192+i] = 14 D edge enables
    set x, 13
    mput mac.inc, x
    ljmp row

prepare:
    ; Set up the three cursors and the initial interval for 10*f.
    set x, 6
    mput mac.pw, x
    set x, 13
    mov isr, x
    in null, 4
    mput mac.wr, isr            ; 208
    set x, 17
    mov isr, x
    set x, 16
    in x, 5
    mput mac.wr, isr            ; 560
    set x, 24
    mov isr, x
    in null, 5
    mput mac.wr, isr            ; 768
    set x, 0
    mput mac.pw, x
    set x, 4
    mov x, ~x
    mput mac.wr, x              ; -5
    set x, 24
    mov x, x + x
    set y, 1
    mov x, x + y
    mput mac.wr, x              ; 49
    set y, 5
    mput mac.wr, y              ; 5
    set y, 1
    mov x, x + y
    mov x, ~x
    mput mac.wr, x              ; -51
    set x, 2
    mput mac.give, x
    set flag, 4
halt:
    jmp halt
