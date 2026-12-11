; AUD branch trace output: engine 1, CLKDIV 1 (one tick = 2 clocks = half an
; AUDCK period). Engine 1 is restarted by the same CTRL write as engine 0, so
; its ticks fall on restart offsets 2, 4, 6, ...: the EVEN ticks (0-based,
; marked E) are the AUDCK falling edges, the ODD ticks (O) the rising edges.
; Rule kept on every path: AUDATA (set/out pins) and AUDSYNC (side-set, pin 9)
; change only on E ticks; O ticks drive the same side value as the E before.
; No instruction can stall (pull only after `skip txdata` saw data), and every
; wait for data is a 2-tick loop, so the parity is static.
;
; Pins: side-set base 9 = AUDSYNC; set/out base 10, 4 pins = AUDATA0..3.
; Host words per message: A[31:16] then A[15:0] (TX FIFO of engine 1).
; Previous address kept in the CRC register: V = prev A[31:16], H = prev A[15:0]
; (CRC_IN / CRC_OUT are off: the CRC unit is only storage).
; OUT_RIGHT: `out` takes the lowest bits first (lowest nibble first).
.program audtx
.side_set 1
; ---- first message: no previous address. Pretend the previous upper half
; was ~A[31:16], so the compare below always chooses 32 bits.
first:
    skip txdata         side 1      ; E
    jmp first           side 1      ; O
    pull                side 1      ; E  OSR = A[31:16]
    mov x, osr          side 1      ; O  X = new hi
    mov crc, ~x         side 1      ; E  V = ~new hi
    jmp got_hi          side 1      ; O  -> got_hi at E
; ---- every later message
loop:
    skip txdata         side 1      ; E
    jmp loop            side 1      ; O
    pull                side 1      ; E  OSR = new hi
    mov x, osr          side 1      ; O  X = new hi
got_hi:
    mov y, crc          side 1      ; E  Y = prev hi
    mov crc, x          side 1      ; O  V = new hi
wait_lo:
    skip txdata         side 1      ; E
    jmp wait_lo         side 1      ; O
    pull                side 1      ; E  OSR = new lo
    mov crc, crc swap   side 1      ; O  V = prev lo, H = new hi
    skip x==y           side 1      ; E  upper 16 equal?
    jmp size32          side 1      ; O  no -> size32 at E
    mov isr, osr        side 1      ; E  ISR = new lo
    out null, 4         side 1      ; O  OSR = new lo >> 4
    mov x, osr          side 1      ; E  X = new lo >> 4
    mov osr, crc        side 1      ; O  OSR = prev lo
    mov crc, isr        side 1      ; E  V = new lo   (H = new hi)
    mov crc, crc swap   side 1      ; O  V = new hi, H = new lo: stored
    out null, 4         side 1      ; E  OSR = prev lo >> 4
    mov y, osr          side 1      ; O  Y = prev lo >> 4
    out null, 4         side 1      ; E  OSR = prev lo >> 8
    skip x!=y           side 1      ; O  upper 28 equal?
    jmp size4           side 1      ; E  yes -> size4 at O
    mov y, osr          side 1      ; O  Y = prev lo >> 8
    mov osr, isr        side 1      ; E  OSR = new lo
    out null, 8         side 1      ; O  OSR = new lo >> 8
    mov x, osr          side 1      ; E  X = new lo >> 8
    mov osr, isr        side 1      ; O  OSR = new lo, for output
    skip x==y           side 1      ; E  upper 24 equal?
    jmp size16          side 1      ; O  no -> size16 at E
; size8 (E): command 1001, A3-A0, A7-A4
    set pins, 9         side 1 [1]  ; E O
    out pins, 4         side 0 [1]  ; E O
    out pins, 4         side 0      ; E
    jmp tail            side 0      ; O  -> tail at E
size16:                             ; E: command 1010, 4 nibbles
    set pins, 10        side 1 [1]
    out pins, 4         side 0 [1]
    out pins, 4         side 0 [1]
    out pins, 4         side 0 [1]
    out pins, 4         side 0      ; E
    jmp tail            side 0      ; O
size4:                              ; O
    mov osr, isr        side 1      ; O  OSR = new lo
    set pins, 8         side 1 [1]  ; E O  command 1000
    out pins, 4         side 0      ; E  A3-A0
    jmp tail            side 0      ; O
size32:                             ; E. X = new hi, OSR = new lo, H = new hi
    mov crc, osr        side 1      ; E  V = new lo
    mov crc, crc swap   side 1      ; O  V = new hi, H = new lo: stored
    set pins, 11        side 1 [1]  ; E O  command 1011
    out pins, 4         side 0 [1]  ; A3-A0
    out pins, 4         side 0 [1]  ; A7-A4
    out pins, 4         side 0 [1]  ; A11-A8
    out pins, 4         side 0      ; E  A15-A12
    mov osr, x          side 0      ; O  OSR = new hi (pins unchanged)
    out pins, 4         side 0 [1]  ; A19-A16
    out pins, 4         side 0 [1]  ; A23-A20
    out pins, 4         side 0 [1]  ; A27-A24
    out pins, 4         side 0 [1]  ; A31-A28
tail:
    set pins, 3         side 1      ; E  AUDSYNC high, AUDATA 0011 (not ready)
    jmp loop            side 1      ; O
