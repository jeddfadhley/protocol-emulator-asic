; Engine 0. CLK = GPIO 8, JMP_PIN = DAT, OUT_RIGHT.
; OSR holds 2*(pulses-1)+DAT. CRC halves hold 160 and 240.
; Flag 5 is high from rise+4 through fall+23 in the other engines.
; Flag 6 records DAT activity since the burst began. Flag 7 rejects.
.program clock
.trap expired
    ljmp startup

bad:
    set flag, 7
    jmp bad

; Same burst. The clock wait below is entered before rise+40.
same:
    skip !flag 6
    jmp bad
    mov x, osr
    set y, 2
    mov x, x + y
    mov osr, x
    set y, 10
    skip x<y
    jmp bad
    jmp high

; First wait for a rise after each fall F.
low:
    wait 1 gpio 8 timeout       ; F+26..306
    mov isr, ~time              ; R+1
    mov x, x + time             ; R+2, X = R-F
    set flag, 5
    set y, 20
    mov y, y + y
    skip x>=y
    jmp bad
    set y, 30
    mov y, y + y
    skip x<y
    jmp x!=y, longer
    jmp same
longer:
    mov y, crc
    skip x>=y
    jmp bad
    mov crc, crc swap
    mov y, crc
    mov crc, crc swap
    skip x<y
    jmp x!=y, bad               ; R+20

    ; Next burst. Send previous symbol LSB first, strobe after data.
    out x, 1
    skip !xodd
    set flag, 0
    out x, 1
    skip !xodd
    set flag, 1
    out x, 1
    skip !xodd
    set flag, 2
    out x, 1
    skip !xodd
    set flag, 3
    set flag, 4                 ; R+33
first:
    clr flag, 6
    set x, 0
    skip !pin
    set x, 1
    mov osr, x
high:
    wait 0 gpio 8 timeout       ; R+39 at latest
    mov x, ~time                ; F+1
    mov y, isr
    mov y, y + time             ; width + 1
    jmp y--, width
width:
    mov isr, x
    mov x, y
    set y, 20
    mov y, y + y
    skip x>=y
    jmp bad
    set y, 30
    mov y, y + y
    skip x<y
    jmp x!=y, reject
    mov x, isr
    set y, 0 [6]
    clr flag, 5
    ljmp low

; Y is nonzero on a high timeout (10 after same, or a threshold).
expired:
    jmp !y, boundary
    set x, 1
    jmp x!=y, reject
    jmp idle
startup:
    jmp pin, reject
idle:
    wait 1 gpio 8
    mov isr, ~time
    set y, 10
    set flag, 5
    ljmp first

reject:
    set flag, 7
    jmp reject
boundary:
    mov x, osr
    set y, 8
    jmp x!=y, reject
    set flag, 3
    set flag, 4
    set y, 1 [31]              ; F+313..344
    mov x, ~time
    wait 1 gpio 8 timeout       ; F+346..626
    mov isr, ~time
    mov x, x + time             ; X = R-F-344, require >= 256
    set flag, 5
    set y, 16
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + y
    skip x>=y
    jmp reject
    ljmp first
