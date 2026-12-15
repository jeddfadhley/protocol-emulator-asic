.program dcf77_tx
; DCF77 time-code transmitter (the demodulated signal: high = carrier
; reduced). One tick = 10 ms (host: CLKDIV + 1 = clk / 100 Hz), one bit =
; 100 ticks: high for 10 ticks, then the data bit for 10 ticks (so a 0 is a
; 100 ms pulse and a 1 a 200 ms pulse), then low. Bit 59 has no pulse, which
; marks the next minute.
;
; Data: 4 words per minute from the TX FIFO, LSB first (autopull, 16):
; 56 data bits = DCF77 bits 0-20, 21-27, 29-34, 36-57, then 8 unused bits.
; The three even-parity bits (28, 35, 58) are computed here: CRC_OUT with
; CRCPOLY = 0x8000 (a 1-bit CRC, x + 1) keeps the XOR of every bit sent by
; `out pins, 1` in CRC[15]; `mov pins, ::crc` sends it.
; Config: out_base = set_base = DATA pin, out_count = set_count = 1,
; out_right, autopull, crc_out, crc_poly = 0x8000, X = 20.

; 2 s of low line before the first minute: the decoder sees the first
; rising edge 1.6-2.4 s after the trace starts as a minute mark.
    nop             [31]
    nop             [31]
    nop             [31]
    nop             [31]
    nop             [31]
    nop             [31]
    nop             [7]
.wrap_target
rawb:                           ; bits 0-20 from the host
    set pins, 1     [9]         ; 10
    out pins, 1     [9]         ; 20
    set pins, 0     [31]        ; 52
    nop             [31]        ; 84
    jmp x--, rawp               ; 85 (rawp: +15)
    mov crc, null               ; 86
    set x, 6        [13]        ; 100
minb:                           ; bits 21-27: minutes
    set pins, 1     [9]
    out pins, 1     [9]
    set pins, 0     [31]
    nop             [31]
    jmp x--, minp               ; 85
    nop             [14]        ; 100
    set pins, 1     [9]         ; bit 28: minute parity
    mov pins, ::crc [9]
    set pins, 0     [31]
    nop             [31]        ; 84
    mov crc, null               ; 85
    set x, 5        [14]        ; 100
hrb:                            ; bits 29-34: hours
    set pins, 1     [9]
    out pins, 1     [9]
    set pins, 0     [31]
    nop             [31]
    jmp x--, hrp
    nop             [14]
    set pins, 1     [9]         ; bit 35: hour parity
    mov pins, ::crc [9]
    set pins, 0     [31]
    nop             [31]
    mov crc, null
    set x, 21       [14]
datb:                           ; bits 36-57: date
    set pins, 1     [9]
    out pins, 1     [9]
    set pins, 0     [31]
    nop             [31]
    jmp x--, datp
    nop             [14]
    set pins, 1     [9]         ; bit 58: date parity
    mov pins, ::crc [9]
    set pins, 0     [31]
    nop             [31]        ; 84
    out null, 8                 ; 85: drop the 8 unused bits
    nop             [14]        ; 100
    nop             [31]        ; bit 59: no pulse
    nop             [31]
    nop             [31]        ; 96
    set x, 20       [3]         ; 100
.wrap
rawp:
    jmp rawb        [14]
minp:
    jmp minb        [14]
hrp:
    jmp hrb         [14]
datp:
    jmp datb        [14]
