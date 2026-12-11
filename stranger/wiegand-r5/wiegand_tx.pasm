; Wiegand reader (transmitter), 26- or 34-bit frames, on one engine.
;
; Clock 50 MHz, CLKDIV = 2499: one tick = 2500 clocks = 50 us exactly.
;   pulse width    Tpw = 1 tick   = 50 us
;   pulse interval Tpi = 40 ticks = 2 ms (leading edge to leading edge)
;   idle between frames >= 1024 ticks = 51.2 ms (gap loop) + the next
;   frame's set-up (about 60 ticks)
; Pins: SET_BASE = OUT_BASE = 8, SET_COUNT = OUT_COUNT = 2. A pin value v
; puts bit 0 on pin 8 (D0) and bit 1 on pin 9 (D1): 3 = idle (both high),
; 2 = D0 low (a 0), 1 = D1 low (a 1). The value 0 (both low) is never
; written: X is 0/1 from `out x, 1` (or `mov x, ::crc` for a parity bit),
; then `skip xodd` + `set x, 2` makes it 1 (a 1) or 2 (a 0), and
; `mov pins, x` starts the pulse. Every path takes the same ticks.
;
; Host words per message (TX FIFO): F (26 or 34), FC, CN, as given.
; Parity is computed here with the CRC unit as a 1-bit LFSR
; (CRCPOLY = 0x8000, CRC_OUT: every `out _, 1` feeds its bit, so CRC[15]
; is the running XOR of the bits shifted out; lower bits stay 0).
; Event flag 0 = "this frame is 26-bit".
;
; Registers during a frame: Y = CN, ISR = FC, CRC V/H = parity bits
; (bit 15), OSR = the shifter, X = the bit being sent / scratch.
; PULL_THRESH = 16, so `jmp !osre` loops until 16 bits have left the OSR.

start:
    set pins, 3                 ; idle (both lines high)
    pull block                  ; F
    out x, 16
    set y, 26
    clr flag, 0
    skip x!=y
    set flag, 0                 ; flag 0 <=> F == 26 (anything else: 34)
    pull block                  ; FC
    mov isr, osr                ; ISR = FC
    pull block                  ; CN
    mov y, osr                  ; Y = CN

; ---- parity of the first half: FC bits (+ CN[15:12] for 26), even ----
    mov crc, null               ; V = 0
    mov osr, isr
    skip !flag 0
    out null, 8                 ; 26: drop the 8 unused top bits (n=8: no CRC feed)
parA:
    out null, 1
    jmp !osre, parA
    mov osr, y                  ; CN
    skip !flag 0
    out null, 1                 ; 26 only: CN bits 15..12 belong to the first half
    skip !flag 0
    out null, 1
    skip !flag 0
    out null, 1
    skip !flag 0
    out null, 1
    mov crc, crc swap           ; H = P1 (even parity bit, in bit 15)
; ---- parity of the second half: the rest of CN, odd ----
    set x, 1
    mov x, ::x                  ; 0x8000
    mov crc, x                  ; V = 0x8000: starts odd
parB:
    out null, 1
    jmp !osre, parB             ; V = P2 (bit 15)

; ---- send the frame ----
    mov crc, crc swap           ; V = P1, H = P2 (H is not stepped with CRC32 = 0)
    mov osr, isr                ; FC ready for the data loop
    skip !flag 0
    out null, 8
; bit 1: P1. Edge at +3; 40 ticks to the first FC edge
    mov x, ::crc                ; bit 15 -> bit 0: X = P1 (0/1)
    skip xodd
    set x, 2
    mov pins, x                 ; pulse starts
    set pins, 3      [31]       ; 1 tick later: idle
; FC bits, MSB first: 40 ticks per pass, edge at +7
fcloop:
    out x, 1         [4]
    skip xodd
    set x, 2
    mov pins, x
    set pins, 3      [30]
    jmp !osre, fcloop
    mov osr, y                  ; CN
; CN bits, MSB first: 40 ticks per pass, edge at +6 (+1 for the mov above)
cnloop:
    out x, 1         [3]
    skip xodd
    set x, 2
    mov pins, x
    set pins, 3      [31]
    jmp !osre, cnloop
; last bit: P2, 40 ticks after the last CN edge
    mov crc, crc swap [2]       ; V = P2
    mov x, ::crc
    skip xodd
    set x, 2
    mov pins, x
    set pins, 3
; ---- idle between frames: 32 x 32 ticks = 51.2 ms, then the next pull ----
    set x, 31
gaploop:
    jmp x--, gaploop [31]
