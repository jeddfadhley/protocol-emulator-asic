.program miller_tx
; Modified Miller transmitter (ISO/IEC 14443 type A, reader to card),
; as sigrok's "miller" decoder reads it with edge = falling.
; The line idles high; a "pause" is a low pulse of 4 ticks.
; One bit = 16 ticks:  CLKDIV = clk / (16 * baud) - 1.
;   X (logic 1):          pause at tick 8 (mid-bit)
;   Z (logic 0 after 0):  pause at tick 0
;   Y (logic 0 after 1):  no pause
; Frame: SOF (Z), the data bits, EOF (a logic 0: Z after a 0, Y after a 1),
; then at least 6 bit times of idle so the decoder ends the message.
; The previous bit is kept in the program counter (state A = after a 0,
; state B = after a 1); every bit ends with 3 decision ticks (13-15).
; Config: set_base = line, set_count = 1, out_right (LSB first),
; autopull, pull_thresh 16. Host drives the line high before starting.
; Host feeds per message: one word N (number of data bits, >= 1), then
; ceil(N/16) words of data, first bit in bit 0.
.wrap_target
    pull                    ; N
    out y, 16               ; Y = bits left; OSR now empty (autopull next)
zbit:                       ; Z: a 0 with a pause at the start (also SOF)
    set pins, 0      [3]    ; t0-3   pause
    set pins, 1      [8]    ; t4-12
deca:                       ; state A: the previous bit was 0
    jmp y--, conta          ; t13
    jmp eofa                ; t14: no more bits
conta:
    out x, 1                ; t14
    jmp !x, zbit            ; t15
xbit:                       ; X: a 1, pause at mid-bit
    nop              [7]    ; t0-7
    set pins, 0      [3]    ; t8-11  pause
    set pins, 1             ; t12
decb:                       ; state B: the previous bit was 1
    jmp y--, contb          ; t13
    jmp eofb                ; t14: no more bits; EOF is Y (no pause)
contb:
    out x, 1                ; t14
    jmp x--, xbit           ; t15
ybit:                       ; Y: a 0 after a 1, no pause
    nop              [11]   ; t0-11
    jmp deca                ; t12
eofa:                       ; EOF after a 0 is Z
    nop                     ; t15
    set pins, 0      [3]    ; t0-3   pause
eofb:
    set pins, 1      [31]   ; idle: >= 6 bit times with no pause
    nop              [31]
    nop              [31]
.wrap
