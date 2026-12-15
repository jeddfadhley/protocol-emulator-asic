; SAE J1850 VPW transmitter, 1x speed, on engine 0.
; CLKDIV = 199: one tick = 200 clocks = 4 us at 50 MHz.
;   short symbol Tv1 = 16 ticks (64 us), long Tv2 = 32 ticks (128 us),
;   SOF Tv3 = 50 ticks (200 us), EOF+IFS >= 77 ticks (308 us).
; Pin 8 (uo_out[0]) = bus, SET_BASE = 8, SET_COUNT = 1. Passive = 0.
; SHIFT: MSB first, no autopull, PULL_THRESH = 8, CRC_OUT on.
; CRCPOLY = 0x1D00 (x^8+x^4+x^3+x^2+1, left-justified), CRC preset 0xFF00.
; Host words per message: n (number of bytes), then each byte (low 8 bits).
; Every edge-to-edge interval is counted in the comments (ticks since the
; edge instruction, inclusive).

.program j1850_tx
.wrap_target
idle:
    set pins, 0      [31]   ; end of last active symbol: EOF + IFS starts (32)
    nop              [31]   ; 64
    nop              [10]   ; 75
    pull block              ; 76 (+ stall while idle): n = number of bytes
    mov y, osr              ; 77 -> passive >= 77 ticks = 308 us before SOF
; ---- SOF: 50 ticks active
    set pins, 1             ; 1   SOF edge
    mov isr, ~null          ; 2
    in null, 8              ; 3   ISR = 0xFF00
    mov crc, isr            ; 4   CRC preset 0xFF (left-justified)
    nop              [31]   ; 36  (give the host time for the first byte)
    nop               [5]   ; 42
    pull block              ; 43  first byte
    out null, 8             ; 44
    mov osr, osr            ; 45  byte now in OSR[15:8], count 0
    jmp y--, sof2           ; 46  y = bytes still to load
sof2:
    nop               [3]   ; 50 -> passive edge
; ---- data bytes: passive symbol (even bit)
P:
    set pins, 0             ; 1   edge
    out x, 1                ; 2   bit (feeds CRC)
    jmp !x, A        [13]   ; 16  0 = passive short
    nop              [15]   ; 32  1 = passive long
; ---- active symbol (odd bit)
A:
    set pins, 1             ; 1   edge
    out x, 1                ; 2   bit (feeds CRC)
    jmp !osre, Amore        ; 3   bits left in this byte
    jmp !y, Acrc            ; 4   no more data bytes: CRC next
    pull block              ; 5   next data byte
    out null, 8             ; 6
    mov osr, osr            ; 7
    jmp y--, Al2            ; 8   (always jumps, y > 0)
Al2:
    jmp x--, P        [7]   ; 16  1 = active short
    nop              [14]   ; 31  0 = active long
    jmp P                   ; 32
Amore:
    jmp x--, P       [12]   ; 16  1 = active short
    nop              [14]   ; 31  0 = active long
    jmp P                   ; 32
Acrc:
    mov osr, ~crc           ; 5   inverted CRC in OSR[15:8], count 0
    jmp x--, PC      [10]   ; 16
    nop              [14]   ; 31
    jmp PC                  ; 32
; ---- CRC byte
PC:
    set pins, 0             ; 1
    out x, 1                ; 2
    jmp !x, AC       [13]   ; 16
    nop              [15]   ; 32
AC:
    set pins, 1             ; 1
    out x, 1                ; 2
    jmp !osre, ACmore       ; 3
    jmp x--, idle    [12]   ; 16  last bit (frame ends active)
    nop              [14]   ; 31
    jmp idle                ; 32
ACmore:
    jmp x--, PC      [12]   ; 16
    nop              [14]   ; 31
    jmp PC                  ; 32
.wrap
