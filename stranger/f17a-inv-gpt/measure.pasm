; Engine 0. Numbers in comments are ticks since the last edge.
; Every timed wait evaluates on ticks 40..999 inclusive. A trap
; following a LOW means gap, following a HIGH means invalid.
.program measure
.trap header
    ljmp start
classify:
    clr flag, 0             ; 6
    skip x<y
    jmp swap
    jmp smaller [3]
swap:
    mov isr, x
    mov x, y
    mov y, isr
    set flag, 0
smaller:
    mov isr, x              ; S = min(H,L)
    mov osr, y              ; B = max(H,L)
    mov x, x + x            ; 2S
    skip x<y
    jmp near
    clr flag, 1
    mov x, x + isr          ; 3S
    mov isr, x
    mov x, x + x
    mov x, x + x            ; 12S
    mov y, y + y
    mov y, y + y            ; 4B
    mov x, x + isr          ; 15S
    skip x>=y
    jmp invalid
    mov x, isr
    mov x, x + x
    mov x, x + x            ; 12S
    mov y, y + osr          ; 5B
    jmp upper [1]

near:
    set flag, 1
    mov x, x + x
    mov x, x + isr          ; 5S
    mov y, y + y
    mov y, y + osr          ; 3B
    skip x>=y
    jmp invalid
    mov osr, y
    mov y, y + y
    mov y, y + y
    mov y, y + osr          ; 15B
    mov osr, x
    mov x, x + x
    mov x, x + osr
    mov x, x + isr          ; 16S
    jmp upper
; Compare X <= Y by testing X-1 < Y. X is positive.
upper:
    jmp x--, compare
compare:
    skip x<y
    jmp invalid
    set flag, 2
    mov y, crc
.wrap
invalid:
    set flag, 4
    jmp invalid

start:
    jmp pin, invalid
header:
    wait 1 pin 0
    skip !flag 5            ; 1  a previous HIGH timed out
    jmp invalid
    set flag, 5             ; 3
    set flag, 3             ; 4  header event
    set flag, 2 [31]        ; 5  strobe
    nop                     ; 37
    ljmp pin, end_header    ; 38-39
    ljmp invalid
end_header:
    wait 0 pin 0 timeout
    mov crc, ~time          ; 1  falling timestamp
    clr flag, 5 [31]        ; 2
    nop [3]                 ; 34
    mov y, crc              ; 38
.wrap_target
low:
    jmp pin, bad            ; 39
    wait 1 pin 0 timeout
    mov x, ~time            ; 1  rising timestamp
    mov y, y + time         ; 2  Y = L exactly
    set flag, 5 [31]        ; 3
    nop [3]                 ; 35
    jmp pin, end_high       ; 39
    jmp bad
end_high:
    wait 0 pin 0 timeout
    mov crc, ~time          ; 1  next falling timestamp
    mov x, x + time         ; 2  X = H exactly
    clr flag, 5             ; 3
    ljmp classify           ; 4-5
bad:
    set flag, 4
    jmp bad
