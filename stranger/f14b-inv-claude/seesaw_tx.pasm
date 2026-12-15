; SEESAW sender, engine 0, CLKDIV 0 (1 tick = 1 clock = 20 ns = 1 sample).
; Pins: SET_BASE 0, SET_COUNT 2: "set pins, 1" = A high, "set pins, 2" = B high.
; TX FIFO (fed by DMA): word n (number of data bytes), then the n bytes.
; CRC unit: CRCPOLY 0x0100, SHIFT.CRC_OUT: every "out ..., 1" does
;   c = ((c << 1) | (c7 ^ bit)) & 255 on CRC[15:8], so a 0 bit is rotl(c, 1)
;   and 8 bits b (MSB first) give c ^ b: the spec's check, computed on chip.
; SHIFT: IN_RIGHT (for the byte moves), OSR shifts left, PULL_THRESH 16.
; Pulse: 40 ticks from "set pins, 1|2" to "set pins, 0".
; Gap:   60 + 75*s ticks from "set pins, 0" to the next pulse.

.wrap_target
top:
    pull block              ; n
    mov y, osr
    set x, 1
    mov y, y + x            ; Y = n + 1 bytes to send (data + check)
    mov isr, null
    in osr, 8               ; ISR = n << 8 (IN_RIGHT)
    mov crc, isr            ; c = n
    out null, 16            ; OSR empty: the first A pulse loads a byte

; ---- pulse on A (40 ticks); at a byte boundary load the next byte ----
pa:
    set pins, 1             ; 1   A high
    jmp !osre, amid         ; 1   bits left: mid-byte
    jmp y--, more           ; 1   (Y decremented either way)
    jmp fin                 ; 1   no bytes left: end of message
more:
    jmp !y, check           ; 1
    pull block              ; 1   data byte (DMA keeps the FIFO full)
    jmp loaded [1]          ; 2
check:
    mov isr, crc            ; 1   ISR = c << 8
    in null, 8              ; 1   ISR = c
    mov osr, isr            ; 1
loaded:
    out null, 7             ; 1   high byte: zeros, not fed to the CRC (n != 1)
    out null, 1             ; 1   one 0 bit: c = rotl(c, 1)
    jmp ext [5]             ; 6   -> 15 ticks at ext, as on the mid path
amid:
    nop [12]                ; 13  -> 2 + 13 = 15 ticks at ext
ext:
    out x, 1                ; 1   high bit of the symbol (fed to the CRC)
    mov x, x + x            ; 1
    out isr, 1              ; 1   low bit (fed to the CRC)
    mov x, x + isr          ; 1   X = symbol 0-3
    nop [20]                ; 21  15 + 4 + 21 = 40
; ---- gap before a B pulse ----
    set pins, 0 [31]        ; 32
    nop [26]                ; 27  59
dlb:
    jmp !x, pb              ; 1   60 + 75*s
    jmp x--, mb [31]        ; 32
mb:
    nop [31]                ; 32
    jmp dlb [9]             ; 10  75 per unit of s

; ---- pulse on B (40 ticks), never at a byte boundary ----
pb:
    set pins, 2             ; 1   B high
    out x, 1                ; 1
    mov x, x + x            ; 1
    out isr, 1              ; 1
    mov x, x + isr          ; 1
    nop [31]                ; 32
    nop [2]                 ; 3   40
; ---- gap before an A pulse ----
    set pins, 0 [31]        ; 32
    nop [26]                ; 27
dla:
    jmp !x, pa              ; 1
    jmp x--, ma [31]        ; 32
ma:
    nop [31]                ; 32
    jmp dla [9]             ; 10

; ---- end of message: finish the last A pulse, then idle >= 2500 ----
fin:
    nop [31]                ; 32  4 + 32
    nop [3]                 ; 4   40
    set pins, 0 [31]        ; 32  start of E
    set x, 31
idle:
    nop [31]
    nop [31]
    jmp x--, idle [31]      ; 32 * 96 = 3072 ticks
.wrap
