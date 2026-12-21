; Engine 0. DMA writes 1, the successive spacings, then ~tail.
; The other engines guard short pulses and signal very long idle.
.program edges
.trap fatal
    ; From the setup marker to the synchronized sample at index 0.
    ; This also handles playback holding sample 0 low throughout setup.
    pull
    out y, 16
lead:
    jmp y--, lead
    mov osr, x                  ; 800 edge slots
    wake txdata
    wait 0 pin 0
    mov y, time
    skip !txdata
    jmp empty
    mov isr, null
    jmp stamp

rise:
    wait 1 pin 0 timeout
    mov y, time
    mov x, x + y                ; d - 1
    mov isr, x
    jmp stamp
fall:
    wake txdata
    wait 0 pin 0
    mov y, time
    mov x, x + y
    skip !txdata
    jmp tail
    skip !flag 2
    mov x, crc                  ; saturate d - 1 at 15999
    mov isr, x
stamp:
    mov x, ~y
    mov y, osr
    jmp y--, room
fatal:
    set flag, 0
halt:
    jmp halt
room:
    mov osr, y
    clr flag, 2
    ; Turn d - 1 into d. First marker is ignored.
    set y, 1
    mov y, y + isr
    mov isr, y
    push
    jmp pin, fall
    jmp rise
tail:
    pull
    mov x, x + osr              ; remove end-marker latency
    skip !flag 2
    mov x, crc
    mov isr, ~x
    push [3]
    set flag, 1
    wait 1 flag 3
    ljmp decode
empty:
    set flag, 5
    jmp halt

; Decode the packed stream. RAM[0] is the next output slot.
; [1] is the next interval address, [2] is the cell countdown in
; this character. Header at 7 and station records at 8..11.
decode:
    set x, 0
    mput mac.pw, x
    set x, 16
    mov x, x + x
    mput mac.wr, x
    set x, 1
    mov isr, x
    in null, 7
    mov x, x + isr
    mput mac.wr, x
    ljmp frame

frame:
    mov crc, null
    clr flag, 7                 ; start at cell 0, DATA low
    set x, 0
    set y, 7
    mov crc, crc swap
    mov crc, y                  ; next byte address
    mov crc, crc swap
    ljmp character
character:
    set y, 2
    mput mac.pw, y
    set y, 9
    mput mac.wr, y
    mov isr, null
cell:
    ; Compare X (current cell) with the next edge's position.
    set y, 1
    mput mac.rd, y
    mput mac.pw, y
    mget y, mac.rdq
    mput mac.rd, y
    mget osr, mac.rdq
    out y, 6
    jmp x!=y, sample
    ; A negative word is a gap, even when its low bits match.
    mov osr, x
    mget x, mac.rdq
    skip !xneg
    jmp hold
    skip flag 7
    jmp now_high
    clr flag, 7
    jmp increment
now_high:
    set flag, 7
increment:
    set y, 1
    mput mac.rd, y
    mget x, mac.rdq
    mov x, x + y
    mput mac.wr, x
hold:
    mov x, osr
sample:
    set y, 1
    mov x, x + y
    set y, 2
    mput mac.pw, y
    mput mac.rd, y
    mget y, mac.rdq
    jmp !y, stop_bit
    jmp y--, bit
bit:
    mput mac.wr, y
    mov osr, x
    set x, 8
    jmp x!=y, data
    skip !flag 7
    jmp badcell
    mov x, osr
    jmp cell
data:
    mov x, osr
    mov y, null
    skip !flag 7
    mov y, ~null
    in y, 1                     ; byte XOR via CRC polynomial 0x0100
    jmp cell
badcell:
    ljmp fatal
stop_bit:
    ljmp save
save:
    skip flag 7
    jmp badcell
    mov osr, ::isr
    out null, 8
    out y, 8
    mov crc, crc swap
    mov isr, crc
    mput mac.pw, isr
    mput mac.wr, y
    set y, 1
    mov y, y + crc
    mov crc, y
    mov crc, crc swap
    set y, 25
    mov y, y + y
    ljmp x!=y, character

    ; Reverse the CRC. Only the six reading columns must XOR to 0.
    mov osr, ::crc
    out null, 2
    out x, 6
    jmp !x, boundary
invalid:
    ljmp fatal
boundary:
    set x, 1
    mput mac.rd, x
    mput mac.pw, x
    mget y, mac.rdq
    mov y, y + x
    mput mac.wr, y
    jmp y--, marker
marker:
    mput mac.rd, y
    mget x, mac.rdq
    skip xneg
    jmp invalid
    mov crc, x                  ; remember whether this is the end
    set x, 7
    mput mac.rd, x
    mget osr, mac.rdq
    out x, 2
    set y, 3
    mov crc, crc swap
    mov crc, y                  ; visit countdown
    mov crc, crc swap
    ljmp visit

repeated:
    ljmp fatal
visit:
    ; X = current ID. Overwrite each visited record with -1.
    mov isr, x
    set y, 8
    mov x, x + y
    mput mac.rd, x
    mput mac.pw, x
    mget x, mac.rdq
    skip !xneg
    jmp repeated
    mov y, ~null
    mput mac.wr, y
    mov osr, x
    out null, 2
    in osr, 6                   ; pair = (current ID << 6) | reading
    mov osr, x                  ; keep next ID
    set y, 0
    mput mac.rd, y
    mget x, mac.rdq
    ; Bound output to 16 complete messages.
    set y, 24
    mov y, y + y
    mov y, y + y
    skip x<y
    jmp reject
    mput mac.pw, x
    mput mac.wr, isr
    set y, 1
    mov x, x + y
    set y, 0
    mput mac.pw, y
    mput mac.wr, x
    out x, 2
    mov crc, crc swap
    mov y, crc
    jmp y--, next
    mov crc, crc swap
    set y, 7
    mput mac.rd, y
    mget osr, mac.rdq
    out y, 2
    jmp x!=y, reject
    mov osr, crc
    out null, 14
    out y, 2
    set x, 3
    ljmp x!=y, frame
    set x, 2
    mput mac.give, x
    set flag, 4
    ljmp halt
next:
    mov crc, y
    mov crc, crc swap
    ljmp visit
reject:
    ljmp fatal
