; Engine 0. One tick per sample. X at the next rising edge is the
; complement of TIME at the previous rise + 2. Y holds position - 6.
.program slots
.trap expired
    mput mac.mula, x          ; ceil(2^20 / 100)
    mput mac.cfg, y           ; shift product right by 20
.wrap_target
lead:
    wait 1 pin 0
    set flag, 5               ; frame open
    mov x, ~time              ; +2
    clr flag, 4               ; forget previous END
    set y, 5
    mov y, ~y [31]            ; position 0
    nop [9]
    jmp pin, bad              ; +47, still high
    jmp next
bad:
    set flag, 7
    wait 0 flag 7
next:
    wait 1 pin 0 timeout      ; +0
    mov x, x + time           ; +1, m - 2
    mov osr, ~time            ; +2
    mov x, x + crc            ; +3, m + 50
    mput mac.mul, x           ; +4
    mov isr, y
    skip !flag 4              ; early rise in the gap
    jmp bad
    mget y, mac.res           ; +8, q = floor((m + 50) / 100)

    ; Exact limits on biased time in RAM[q] and RAM[~q & 1023].
    ; MAC reads take two busy clocks. RX DMA only runs after both.
    mput mac.rd, y            ; +9
    mget y, mac.rdq           ; +12
    skip x>=y
    jmp bad
    mget y, mac.res
    mov y, ~y
    mput mac.rd, y            ; +17
    mget y, mac.rdq           ; +20
    skip x<y
    jmp bad
    mget x, mac.res
    set y, 11
    skip x<y
    mov x, y                  ; q=12 only accepted for m=1150, k=11
    mov x, x + isr            ; +27, new position
    set y, 6
    skip x<y                  ; unsigned rejects negatives too
    jmp bad
    set y, 5
    mov y, ~y
    mov y, y + x
    mov isr, osr
    mov osr, x
    out x, 1                  ; +36, LSB first
    skip !xodd
    set flag, 0
    out x, 1
    skip !xodd
    set flag, 1
    out x, 1
    skip !xodd
    set flag, 2
    set flag, 3               ; +45, position ready
    mov x, isr
    jmp pin, bad              ; +47, maximum width
    jmp next                  ; +48
expired:
    skip flag 4               ; silence is legal only after END
    jmp bad
    jmp pin, bad              ; last forbidden sample, +2999
.wrap
