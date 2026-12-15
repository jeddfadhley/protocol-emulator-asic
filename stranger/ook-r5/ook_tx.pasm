; Oregon Scientific v3.0 OOK transmitter (baseband), one engine.
; CLKDIV 625: 1 tick = 626 clocks at 50 MHz. Half bit cell = 39 ticks
; = 24,414 clocks (spec 24,414.0625), bit cell = 78 ticks = 48,828 clocks.
; Manchester: a 1 is high then low, a 0 low then high (edge at mid-cell).
;
; Pin: data on pin 8 (set_base = out_base = 8, 1 pin).
; SHIFT: OSR shifts left (MSB first), autopull at 16 bits.
; Host words per message: n (number of data nibbles), id, channel<<12 |
; rolling<<4 | flags, then the data nibbles packed 4 per word, first nibble
; in bits 15..12. The firmware sends preamble and sync, every nibble LSB
; first, sums the nibbles and sends the 8-bit sum low nibble first.
;
; Registers: X = bits to send (current bit in X[15]); Y = running nibble
; sum; CRC register (CRC unit unused) = nibbles still to send after the
; current one; ISR = the current nibble.
;
; P1 = the first-half pin write of a bit, P2 = the mid-cell write. Every
; P1 -> P2 and P2 -> next P1 is exactly 39 ticks (counted in comments).

top:
    pull block              ; header word: n
    out x, 16               ; X = n
    set y, 7
    mov x, x + y            ; X = n + 7 = nibbles after sync - 1
    mov crc, x
    set y, 0                ; checksum = 0
    set x, 23               ; 24 preamble bits
pre:
    set pins, 1 [31]        ; P1 (1): 32
    nop [6]                 ; 39
    set pins, 0 [31]        ; P2: 32
    jmp x--, pre [6]        ; 39
; sync nibble 0xA, LSB first: 0 1 0 1
    set pins, 0 [31]        ; b0 P1
    nop [6]
    set pins, 1 [31]        ; b0 P2
    nop [6]
    set pins, 1 [31]        ; b1 P1
    nop [6]
    set pins, 0 [31]        ; b1 P2
    nop [6]
    set pins, 0 [31]        ; b2 P1
    nop [6]
    set pins, 1 [31]        ; b2 P2
    nop [6]
    set pins, 1 [31]        ; b3 P1
    nop [6]
    set pins, 0 [31]        ; b3 P2: 32
    jmp load [3]            ; 36, + 3 in load = 39
; between nibbles (entered 32 ticks after a P2)
dec:
    mov x, crc              ; 33
    jmp !x, csum            ; 34
    jmp x--, dec2           ; 35 (X != 0 here: just decrements)
dec2:
    mov crc, x              ; 36
load:
    out isr, 4              ; 37 (autopull)
    mov y, y + isr          ; 38
    mov x, ::isr            ; 39: X[15..12] = nibble bits 0..3
; bit 0
    mov pins, ::x [31]      ; P1 = X[15]: 32
    mov x, ~x [6]           ; 39
    mov pins, ::x [31]      ; P2 = !X[15]: 32
    mov x, ~x [2]           ; 35
    mov x, x + x [3]        ; 39
; bit 1
    mov pins, ::x [31]
    mov x, ~x [6]
    mov pins, ::x [31]
    mov x, ~x [2]
    mov x, x + x [3]
; bit 2
    mov pins, ::x [31]
    mov x, ~x [6]
    mov pins, ::x [31]
    mov x, ~x [2]
    mov x, x + x [3]
; bit 3
    mov pins, ::x [31]
    mov x, ~x [6]
    mov pins, ::x [30]      ; P2: 31
    jmp dec                 ; 32
; checksum (entered 34 ticks after the last data P2)
csum:
    mov x, ::y              ; 35: X[15..8] = sum bits 0..7
    set y, 7 [3]            ; 39
cbit:
    mov pins, ::x [31]      ; P1: 32
    mov x, ~x [6]           ; 39
    mov pins, ::x [31]      ; P2: 32
    mov x, ~x [2]           ; 35
    mov x, x + x [1]        ; 37
    jmp y--, cbit [1]       ; 39
; end of the last bit cell: line low, then >= 10 ms of silence
    set pins, 0
    set x, 31
gap:
    jmp x--, gap [31]       ; 32 x 32 ticks = 641,024 clocks = 12.8 ms

