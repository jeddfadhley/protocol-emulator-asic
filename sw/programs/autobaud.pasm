.program autobaud
; UART 8N1 receiver for an unknown baud rate. The sender first sends the
; sync byte 0x55 (as LIN does). Its falling edges are 8 bit times apart from
; the start bit to bit 7, so the program times them with TIME at one-clock
; resolution, divides by 8 with rounding, pushes the measured bit period T
; (in ticks) as the first RX word, then receives every following byte at
; that rate (data in bits [7:0], one word per byte).
;
; Config: CLKDIV 0, in_base = RX pin, in_right, pull_thresh 8, no autopush
; or autopull. Range at CLKDIV 0: T from 10.5 to 65,540 ticks (see
; docs/programming.md, "Autobaud as a program").
;
; TIME is 16 bits, so 8 T wraps below about 6 kbaud at 50 MHz. The program
; resolves the wrap with the start-bit width T1 (exact, it fits):
;   r = D - 8 T1 (D = 8 T modulo 2^16, r small and signed)
;   T = T1 + floor((r + 4) / 8)  = round(D / 8)
; The division is an unsigned shift of r + 4 + 0x8000 (ISR, in_right); the
; 0x1000 the bias adds after the shift is taken off again through OSR.
; Each TIME read is one tick after its WAIT, so the offsets cancel.
;
; No stop-bit check: the stop bit is not sampled, so a framing error is not
; reported (that keeps the gap before the next start bit short).

sync:
    wait 1 pin 0            ; line idle
    wait 0 pin 0            ; e0: start bit of 0x55
    mov osr, time           ; OSR = e0 + 1
    mov isr, ~osr           ; ISR = ~(e0 + 1), kept until the end
    wait 1 pin 0            ; e1: bit 0 (1), at T
    mov y, time
    mov y, y + isr          ; Y = T1 - 1
    set x, 15
    mov x, ::x              ; 0xF000
    mov x, x + y
    mov osr, x              ; OSR = T1 - 1 - 0x1000
    wait 0 pin 0            ; e2 (not timed: only the level matters)
    mov y, y + y
    mov y, y + y
    mov y, y + y            ; Y = 8 (T1 - 1)
    mov y, ~y
    wait 1 pin 0            ; e3
    set x, 1
    mov x, ::x              ; 0x8000
    mov y, y + x
    set x, 6
    mov y, y + x            ; Y = ~(8 (T1 - 1)) + 0x8006
    wait 0 pin 0            ; e4
    wait 1 pin 0            ; e5
    wait 0 pin 0            ; e6
    wait 1 pin 0            ; e7
    wait 0 pin 0            ; e8: bit 7 (0), at 8 T
    mov x, time
    mov x, x + isr          ; X = D - 1
    mov x, x + y            ; X = r + 4 + 8 + 0x8000
    mov isr, x
    in null, 3              ; ISR = floor((r + 4) / 8) + 1 + 0x1000
    mov x, isr
    mov y, osr
    mov x, x + y            ; X = T = T1 + floor((r + 4) / 8)
    mov isr, x
    push noblock            ; report T to the host
    set y, 4
    mov y, ~y
    mov y, y + x            ; Y = P = T - 5, kept for good

.wrap_target
frame:
    set x, 3                ; X = P/2 + 3: with the first full period, the
    mov isr, y              ; first sample is 1.5 T after the start edge
    in null, 1
    mov x, x + isr
    mov isr, null
    mov osr, null           ; OSR count 0: the bit counter
    wait 1 pin 0            ; stop bit or idle
    wait 0 pin 0            ; start bit
half:
    jmp x--, half           ; X + 1 ticks
bit:
    mov x, y
dly:
    jmp x--, dly            ; X + 1 ticks
    in pins, 1              ; sample
    out null, 1             ; count the bit
    jmp !osre, bit          ; 8 bits, P + 5 = T ticks each
    in null, 8              ; data to bits [7:0]
    push noblock
.wrap
