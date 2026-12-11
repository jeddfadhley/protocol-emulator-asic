; XY2-100 transmitter, channel X only. CLKDIV 0 at 50 MHz: 1 tick = 20 ns.
; One bit = 25 ticks (500 ns): CLOCK high 13 ticks (260 ns), low 12 (240 ns).
; Side-set (base pin 8): bit 0 = CLOCK (pin 8), bit 1 = SYNC (pin 9).
; DATA (pin 10) = OUT_BASE = SET_BASE.
; Parity: the CRC unit with CRCPOLY 0x8000 and SHIFT.CRC_OUT is a 1-bit
; running XOR of every `out ..., 1`; CRC[15] = parity of D15..D0. The
; control bits 001 hold one 1, so the even-parity bit is ~CRC[15].
.program xy2
.side_set 2
.wrap_target
; ---- bit 1: C2 = 0. The rising edge is the end of the previous frame
; (or the first rise after start); CLOCK waits high here for a message.
    pull block          side 3        ; t0 rise (SYNC high)
    mov crc, null       side 3        ; t1 parity accumulator = 0
    set x, 15           side 3        ; t2 16 data bits
    set pins, 0         side 3 [7]    ; t3-t10 DATA = C2
    nop                 side 3 [1]    ; t11-t12 -> 13 ticks high
    nop                 side 2 [5]    ; t13 fall
    nop                 side 2 [5]    ; -> 12 ticks low
; ---- bit 2: C1 = 0
    set pins, 0         side 3 [7]    ; rise
    nop                 side 3 [4]    ; 13 high
    nop                 side 2 [5]    ; fall
    nop                 side 2 [5]    ; 12 low
; ---- bit 3: C0 = 1
    set pins, 1         side 3 [7]
    nop                 side 3 [4]
    nop                 side 2 [5]
    nop                 side 2 [5]
; ---- bits 4-19: D15..D0, MSB first (also fed to the CRC)
dloop:
    out pins, 1         side 3 [6]    ; rise + data bit, 7 ticks
    nop                 side 3 [5]    ; 13 high
    nop                 side 2 [5]    ; fall
    jmp x--, dloop      side 2 [5]    ; 12 low
; ---- bit 20: parity, SYNC low
    mov osr, ~crc       side 1        ; rise, SYNC low; OSR[15] = parity bit
    out pins, 1         side 1 [7]    ; DATA = parity (1 tick after the rise)
    nop                 side 1 [3]    ; 13 high
    nop                 side 0 [5]    ; fall (servo latches SYNC = 0)
    nop                 side 0 [5]    ; 12 low; the wrap's pull rises
.wrap
