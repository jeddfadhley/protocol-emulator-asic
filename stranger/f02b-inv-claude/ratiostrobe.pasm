; RATIOSTROBE sender, engine 0.  CLKDIV = 1: one tick = 2 clocks = 40 ns.
; Pins: side-set (1 bit) = STB on pin 0; set pins (SET_BASE 1, count 1) = DAT on pin 1.
; Slot = 300 ticks (600 samples).  Tick 0 of a slot is the STB edge.
;   ticks 0..28   lead (Y = 7 - digit, X = 7)
;   ticks 29..268 eight 30-tick units; in unit i DAT is high from tick 30(i+1)
;                 for 20 ticks iff X (= 7 - i) == Y, i.e. i == digit
;   ticks 269..299 trailing / value-boundary work
; Registers in a frame: OSR = inverted digits (7 - d, MSB first),
;   ISR = words still to send (0xFFFF once CHECK is loaded),
;   CRC V = c << 4 (12-bit left-justified; CRCPOLY = 0x0010 makes each
;   OUT x,1 a 12-bit rotate-left-by-1 with the bit XORed into bit 0),
;   CRC H = 0x5A30 (the CHECK seed, kept for every frame).
; Configuration (handin.py): PULL_THRESH = 12, CRC_OUT on, CRCPOLY 0x0010.
.side_set 1
.wrap_target
idle:
    pull block          side 0      ; OSR = n (number of words)
    mov x, osr          side 0
    jmp x--, a1         side 0      ; X = n - 1 = H
a1:
    mov isr, osr        side 0      ; ISR = n words to send
    wake txdata         side 0
    wait 1 flag 7       side 0      ; flag 7 is never set: wait until word 1 is queued
    mov crc, crc swap   side 0      ; V = 0x5A30 (from H)
    mov y, crc          side 0
    mov crc, crc swap   side 0      ; H = 0x5A30 again
    mov crc, y          side 0      ; V = 0x5A30: c = 0x5A3
    mov osr, x          side 0      ; OSR = H (0..7)
    out null, 11        side 0      ; next 5 bits: 0, 0, h2, h1, h0
    set y, 4            side 0
f0:
    out null, 1         side 0      ; 5 feeds: 12 rotations are the identity, so
    jmp y--, f0         side 0      ; 2 zeros + 3 bits = rotl5(c) XOR H
    mov osr, ~x         side 0      ; low 3 bits = 7 - H
    out null, 13        side 0
    set x, 7            side 0
    out y, 3            side 1 [15] ; e_0: STB rises (tick 0 of slot 0)
    jmp uE              side 1 [12] ; uE at tick 29

; ---------------- odd slot (STB low) ----------------
slotO:
    out y, 3            side 0 [13] ; tick 0
    set x, 7            side 0 [14] ; tick 14
uO:
    skip x!=y           side 0      ; unit tick 0
    set pins, 1         side 0 [15] ; unit tick 1: DAT up (if this is the digit)
    nop                 side 0 [3]
    set pins, 0         side 0 [7]  ; unit tick 21: DAT down
    jmp x--, uO         side 0      ; unit tick 29
    nop                 side 0 [15] ; tick 269
    nop                 side 0 [14] ; tick 285
; ---------------- even slot (STB high) ----------------
slotE:
    out y, 3            side 1 [13] ; tick 0
    set x, 7            side 1 [14]
uE:
    skip x!=y           side 1
    set pins, 1         side 1 [15]
    nop                 side 1 [3]
    set pins, 0         side 1 [7]
    jmp x--, uE         side 1
    jmp !osre, contE    side 1      ; tick 269: digits left in this value?
    ; ---- value boundary (tick 270) ----
    mov x, ~isr         side 1      ; 270
    ljmp !x, endframe   side 1      ; 271-272: CHECK was the last value
    mov x, isr          side 1      ; 273
    ljmp !x, docheck    side 1      ; 274-275: no words left
    jmp x--, b1         side 1      ; 276
b1:
    mov isr, x          side 1      ; 277
    mov osr, null       side 1      ; 278
    out null, 1         side 1      ; 279 feed 0
    pull block          side 1      ; 280 OSR = word
    mov x, ~osr         side 1      ; 281
    set y, 7            side 1      ; 282
f1:
    out null, 1         side 1      ; 283..298: 8 feeds
    jmp y--, f1         side 1
    out null, 1         side 1      ; 299 (9 of 16)
    set y, 6            side 0      ; 300: STB falls (odd slot starts)
f2:
    out null, 1         side 0      ; 301..314: 7 feeds
    jmp y--, f2         side 0
    mov osr, x          side 0      ; 315: OSR = ~word
    out null, 4         side 0      ; 316
    out y, 3            side 0      ; 317
    set x, 7            side 0      ; 318
    jmp uO              side 0 [9]  ; 319..328, uO at 329
contE:
    nop                 side 1 [15] ; 270
    jmp slotO           side 1 [13] ; 286, slotO at 300
docheck:
    mov osr, ~crc       side 1      ; 276: OSR = ~(CHECK << 4), 12 bits used
    mov isr, ~null      side 1      ; 277: mark "CHECK loaded"
    nop                 side 1 [15] ; 278
    ljmp slotO          side 1 [4]  ; 294-295, slotO at 300
endframe:
    nop                 side 1 [15] ; 273
    nop                 side 1 [10] ; 289
    set x, 3            side 0      ; 300: e_D, STB falls; gap of ~2060 ticks
gap:
    set y, 31           side 0
g1:
    jmp y--, g1         side 0 [15]
    jmp x--, gap        side 0
.wrap
