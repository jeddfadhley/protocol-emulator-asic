.program em4100_tx
; EM4100 tag transmitter. Manchester as sigrok's em4100 decoder reads it with
; polarity active-high: bit b = level b for the first half, !b for the second.
; 64-bit frame: 9 header ones, 10 rows of (4 data bits + even row parity),
; 4 column parity bits, stop bit 0. Frames follow each other back to back.
; The firmware makes the header, both parities and the stop bit.
; One half bit = 32 ticks: every pin write is 32 ticks after the previous one.
;
; Config: OUT_BASE = SET_BASE = pin, OUT_COUNT = 1, SET_COUNT = 1, MSB first,
;         SHIFT.CRC_OUT, CRCPOLY = 0x1000 (CRC-4 with poly x^4 + 1: its four
;         bits are the four column parities, left-justified).
; Host: line idle high (PIN_SET); one TX FIFO word per row:
;         [15:12] the nibble, [10] = 1 on row 10.
; When no next frame is queued after a stop bit, one extra 0 bit is sent
; (an edge after the stop bit, which the decoder needs to read it); the line
; then rests high until the next frame.
; Registers: X = current bit / header counter, Y = row parity.
.wrap_target
frame:
    pull block               ; 1   row 1's word (stalls here when idle, line high)
    mov crc, null            ; 1   column parities = 0
    set y, 0                 ; 1   row parity
    set x, 8                 ; 1   9 header bits
hdr:
    nop [1]                  ; 2   (stands for a data bit's out + add)
    set pins, 1 [31]         ; 32  first half high
    set pins, 0 [27]         ; 28  second half low
    jmp x--, hdr [1]         ; 2   -> 28 + 2 + 2 = 32; on exit 30 + out + add
row:
    out x, 1                 ; 1   data bit 1 (feeds the column CRC)
    mov y, y + x             ; 1   row parity
    mov pins, x [31]         ; 32
    mov pins, ~x [29]        ; 30 + out + add = 32
    out x, 1                 ; bit 2
    mov y, y + x
    mov pins, x [31]
    mov pins, ~x [29]
    out x, 1                 ; bit 3
    mov y, y + x
    mov pins, x [31]
    mov pins, ~x [29]
    out x, 1                 ; bit 4
    mov y, y + x
    mov pins, x [31]
    mov pins, ~x [31]        ; 32
    mov pins, y [31]         ; row parity (bit 0 of the sum)
    mov pins, ~y [24]        ; 25
    set y, 0                 ; 1
    out x, 2                 ; 1   last-row flag (n = 2: not fed to the CRC)
    jmp !x, nextrow          ; 1   -> 28 + pull + jmp + out + add = 32
    mov osr, crc [2]         ; 3   -> 28 + 3 + out = 32
    out x, 1                 ; column 1
    mov pins, x [31]
    mov pins, ~x [30]
    out x, 1                 ; column 2
    mov pins, x [31]
    mov pins, ~x [30]
    out x, 1                 ; column 3
    mov pins, x [31]
    mov pins, ~x [30]
    out x, 1                 ; column 4
    mov pins, x [31]
    mov pins, ~x [30]
    out x, 1                 ; stop bit: CRC bit 11, always 0
    mov pins, x [31]
    mov pins, ~x [23]        ; 24
    skip txdata              ; 1
    jmp tail                 ; 1   -> 26 + pull..set x (4) + nop [1] (2) = 32
.wrap
nextrow:
    pull block               ; 1   rows 2-10 (the host keeps the FIFO fed)
    jmp row                  ; 1
tail:
    nop [5]                  ; 6   -> 26 + 6 = 32
    set pins, 0 [31]         ; 32  a 0 bit: low ...
    set pins, 1 [31]         ; ... then high, and the line rests high,
    jmp frame [31]           ; long enough that a next header's first half
                             ; reads as part of one long pulse
