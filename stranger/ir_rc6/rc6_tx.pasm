.program rc6_tx
; RC-6 mode 0 transmitter (demodulated envelope, active high: mark = 1).
; One tick = 1389 clocks at 50 MHz (CLKDIV = 1388), so T = 16 ticks =
; 22224 clocks = 444.5 us (RC-6 T = 444.4 us).
; Frame: leader 6T mark, 2T space, start bit, 3 mode bits, toggle bit
; (2T + 2T), 16 bits (address 8, command 8), then >= 20T of space.
; A bit is Manchester: 1 = mark then space, 0 = space then mark.
; Words per frame from the TX FIFO (both must be queued together):
;   A: [15] toggle, [3:0] start bit and mode (1, m2, m1, m0)
;   D: [15:8] address, [7:0] command, sent MSB first
; Config: out_base = set_base = the IR pin, out_count = set_count = 1,
; MSB first (shift left), PULL_THRESH = 16.
.wrap_target
    pull                    ; A
    out y, 1                ; Y = toggle
    out null, 11            ; 4 header bits left in the OSR
    set pins, 1     [31]    ; leader mark: 32 + 32 + 32 = 6T
    nop             [31]
    nop             [31]
    set pins, 0     [30]    ; leader space: 31 + the first out = 2T
hdr:
    out x, 1                ; 1 tick
    mov pins, x     [15]    ; first half: 16 ticks
    mov pins, ~x    [13]    ; second half: 14 + jmp + (out | pull) = 16
    jmp !osre, hdr
    pull                    ; D (already queued with A: no stall)
    mov pins, y     [31]    ; toggle first half: 2T
    mov pins, ~y    [30]    ; toggle second half: 31 + out = 2T
dat:
    out x, 1
    mov pins, x     [15]
    mov pins, ~x    [13]
    jmp !osre, dat
    nop                     ; the last half also lasts 16 ticks
    set pins, 0             ; space
    set y, 19
gap:
    jmp y--, gap    [15]    ; 20 x 16 ticks = 20T of space before the next frame
.wrap
