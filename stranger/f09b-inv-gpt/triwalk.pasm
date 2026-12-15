.program triwalk
; Engine 0, one tick per sample. MSB first, PULL_THRESH=16, CRC_OUT.
; Both DMA transfers contain one raw node word, then one word per byte.
.wrap_target
    pull [2]                 ; skip node on the counting pass
    set x, 0
    set y, 1
count:
    skip txdata              ; uncontended DMA refills before this test
    jmp counted
    pull [2]
    mov x, x + y
    jmp count
counted:
    push                     ; acknowledge, keep byte count in X
    pull                     ; node again, now for transmission
    mov isr, osr
    in x, 4                  ; low 11 bits = node followed by count
    mov osr, isr
    out null, 5              ; discard padding, leave 11 bits

    ; START lasts 6*32 + 2 + 6 (first step) = 200 samples.
    set pins, 0 [31]
    set x, 5 [31]
    mov isr, x [31]
    set x, 10 [31]
    in x, 4 [31]
    in null, 8 [31]
    mov crc, isr             ; 0x5A00
    set y, 0                 ; START is class zero

step:
    ; Six ticks. For s = class + bit in 0..3, add 1 if s <= 1,
    ; else add ~1 = -2. Both routes give (s + 1) mod 3.
    out x, 1                 ; also clocks CRC
    mov y, y + x
    set x, 1
    skip x>=y
    mov x, ~x
    mov y, y + x

    ; From this edge to the next: 2 + 20*(Y+1) + 12 + 6.
    mov pins, ~pins          ; toggle LINE using loopback
    mov x, y
hold:
    jmp x--, hold [19]
    ; Dispatch and refill take 12 ticks, including cancelled jumps.
    skip osre
    jmp same_word
    skip !flag 0
    jmp end_mark
    skip !txdata
    jmp next_byte
    set flag, 0              ; no more bytes, send CRC once
    mov osr, crc
    out isr, 8               ; right-align a snapshot like a data byte
    mov osr, isr
    out null, 8
    jmp step
next_byte:
    pull
    out null, 8
    jmp step [3]
same_word:
    jmp step [9]

end_mark:
    clr flag, 0 [13]         ; 4 dispatch ticks + 14 instead of 12 + 6
    set pins, 0 [18]         ; repeat last class for 20 + 20*(Y+1)
    mov x, y
hold_end:
    jmp x--, hold_end [19]
    set pins, 1
    set x, 31
gap:
    jmp x--, gap [31]        ; 1024 idle clocks before completion
    push                     ; host can now reuse packet RAM
.wrap
