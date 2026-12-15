; OTQ-4 receiver, engine 2: event detector and interval check.
;
; IN_BASE 14, line decoder enabled with BITINC 0 (so pins 12-14, the host SPI
; pins, read as constants). Y holds the settled snapshot of all 16 pins; a
; 2-tick poll compares the pins with it. On the first change (tick T):
;   T+2  set flag 0  (strobe for engine 0)
;   T+3  set flag 1  (strobe for engine 1)
;   T+4..T+15 interval check: d = T - T(previous event), in ticks = samples
;        error flag 2 unless 42 <= d <= 58 or d >= 250
;   T+16 Y = new snapshot (engines 0 and 1 also sample at T+16)
; Constants: ISR = -41, OSR = -17 (built here), CRC_X (H) = 191 (host).
; V (CRC) holds the TIME of the previous event.
.program otq_edge
init:
    set x, 20
    mov x, x + x            ; 40
    mov isr, ~x             ; -41
    set x, 16
    mov osr, ~x             ; -17
    mov crc, null           ; previous event time
    mov y, pins
.wrap_target
poll:
    mov x, pins
    jmp x!=y, edge
.wrap
edge:
    set flag, 0             ; T+2
    set flag, 1             ; T+3
    mov x, ~crc             ; ~prev
    mov crc, time           ; V = now
    mov x, x + crc          ; d - 1
    mov x, x + isr          ; d - 42
    skip !xneg
    set flag, 2             ; d < 42
    mov x, x + osr          ; d - 59
    mov crc, crc swap       ; V = 191, H = now
    mov y, crc
    mov crc, crc swap       ; V = now, H = 191
    skip x>=y               ; unsigned: 0 <= d-59 < 191  <=>  59 <= d <= 249
    set flag, 2
    mov y, pins             ; T+16: settled snapshot
    jmp poll
