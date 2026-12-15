.program frame
.define ONE 1
.define EARLY 2
.define BIT 3
.define END 5
.define ERROR 7
.trap bad

; Engine 2 is enabled by the last write of setup. The first tick is
; clock 0 of receive on the model. A sample reaches WAIT BIT after
; 1 bench clock + 2 synchronizer clocks + 10 rail-engine clocks.
; First legal strobe at 2000 + 500 + 13. Check EARLY four ticks before.
    set x, 4
lead:
    set y, 29
delay:
    jmp y--, delay [15]
    jmp x--, lead
    nop [31]
    nop [31]
    nop [26]
    jmp init

bad:
    set flag, ERROR
halt:
    jmp halt

; CRC_X holds (0xff << 1), CRC holds 256. X is (R << 1) | (j & 1).
; Y is 0 during the header, then the number of words remaining.
; OSR is an all-ones source with one bit left per field bit.
init:
    mov crc, crc swap
    mov x, crc
    mov crc, crc swap
    set y, 0
    mov osr, ~null
    out null, 10
    skip !flag EARLY
    jmp bad
    wait 1 flag BIT
    jmp payload
next_bit:
    skip !flag EARLY      ; +36, sees an edge up to and including +39
    jmp bad
    wait 1 flag BIT timeout   ; +38..+60, TIMEOUT=22
    nop
payload:
    clr flag, EARLY       ; +2
    skip !flag ONE
    mov x, x + crc        ; add b << 8. Carry out of bit 8 is ignored by table
    mput mac.rd, x
    skip !flag ONE
    in osr, 1
    skip flag ONE
    in null, 1
    mget x, mac.rdq       ; +10
    out null, 1
    jmp !osre, more       ; +12
    jmp !y, header
    push                  ; +14 complete 16-bit word
    jmp y--, field [4]    ; +15, Y was positive

header:
    mov osr, isr          ; +14
    out y, 3              ; k
    out isr, 3            ; ch
    push
    mov isr, y
    push
field:
    jmp !y, trailer       ; +20
    mov osr, ~null
    jmp next_bit [13]     ; +22 -> +36
more:
    jmp next_bit [22]     ; +13 -> +36

trailer:
    mov osr, x            ; +21. Strip phase bit, save expected CRC
    out null, 1
    out x, 8
    set y, 7
    mov osr, ~null
    ljmp crc_bit [8]      ; +26..+35

crc_bit:
    skip !flag EARLY
    jmp bad
    wait 1 flag BIT timeout
    clr flag, EARLY
    skip !flag ONE
    in osr, 1
    skip flag ONE
    in null, 1
    nop

    jmp y--, more_crc     ; +7
    mov y, isr
    jmp x!=y, reject [26] ; +9 -> +36
    skip !flag EARLY
    jmp reject
    wait 1 flag BIT timeout

    ; Z itself is the parity of the number of zeros. The first
    ; closing bit must make or keep Z low. Last edge must be O.
    clr flag, EARLY
    jmp pin, reject [31]  ; +2
    nop [1]
    skip !flag EARLY
    jmp reject
    wait 1 flag BIT timeout
    clr flag, EARLY
    skip flag ONE
    jmp reject
    mov isr, null
    in pins, 2
    mov x, isr
    jmp !x, gap
reject:
    ljmp bad

more_crc:
    ljmp crc_bit [26]     ; +8..+35

gap:
    ; Check the end marker at +486 and EARLY at +496. A new frame
    ; at +500 or later can then start without any upper bound.
    set x, 28             ; +8
idle:
    jmp x--, idle [15]    ; +9..+472
    nop [12]
    skip !flag END        ; +486
    jmp reject
    ljmp init             ; +488
