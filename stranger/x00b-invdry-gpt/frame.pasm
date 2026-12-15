; Engine 1. BIT is stable before READY and until the next TICK ends.
; Flag READY is consumed by WAIT. OUT shifts right, IN shifts left.
.program frame
.define BIT 0
.define READY 1
.define LAST 2
.define BUSY 5
.define BAD 6
.define HEADER 7
.trap complete

frame:
    mov osr, ~null
    mov isr, osr
    in null, 8                  ; 0xff00, no one-bit CRC step
    mov crc, isr
    mov isr, null
    set flag, HEADER
byte:
    set x, 7
bitloop:
    wait 1 flag READY
    skip flag BIT
    in null, 1
    skip !flag BIT
    in osr, 1                   ; exactly one IN feeds CRC per bit
    jmp x--, bitloop
    skip !flag HEADER
    jmp header
    jmp !y, residue
    push block                  ; one complete data byte
    jmp y--, byte

header:
    clr flag, HEADER
    mov osr, isr
    out y, 4                    ; data bytes remaining
    out x, 4                    ; tag
    mov isr, x
    push block
    mov isr, y
    push block
    mov osr, ~null
    jmp byte

residue:
    set flag, LAST              ; tell engine 0 this TOCK ends the frame
    mov x, crc                  ; feeding the correct R leaves zero
    jmp !x, gap
    jmp error
gap:
    wait 1 pin 0                ; first idle sample at t
    wait 0 pin 0 timeout        ; fall at t+1 .. t+899 is an error
error:
    set flag, BAD
    jmp error

complete:                       ; trap at t+899, clear BUSY at t+900
    clr flag, BUSY
    jmp frame
