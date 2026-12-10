; NEC infrared transmitter (demodulated, active-low output as from an IR
; receiver module: line idles high, a "pulse" is low).
;
; One tick = 70 us (host sets CLKDIV), so the NEC unit of 560 us = 8 ticks.
;   leader:  9000 us low  = 128 ticks, 4500 us high = 64 ticks
;   bit:      560 us low  =   8 ticks, then high 8 ticks (0) or 24 ticks (1)
;   stop:     560 us low  =   8 ticks
;   gap:     ~40 ms high after each frame (577 ticks) before the next pull
;
; Host config: SET_BASE = IR pin, SET_COUNT = 1, OUT_RIGHT (LSB first),
; AUTOPULL with PULL_THRESH 16. Per frame the host pushes two words:
;   word 0 = 16-bit address, word 1 = command | (~command << 8).
; The explicit pull loads word 0; the 17th `out` autopulls word 1.
.program nec_tx
.wrap_target
    pull block                 ; wait for a frame (line idles high)
    set pins, 0      [31]      ; leader pulse: 32
    nop              [31]      ; 64
    nop              [31]      ; 96
    nop              [31]      ; 128 ticks low
    set pins, 1      [31]      ; leader pause: 32
    nop              [30]      ; 63
    set y, 31                  ; 64 ticks high; 32 bits
bit:
    set pins, 0      [7]       ; bit pulse: 8 ticks low
    set pins, 1                ; pause: 1
    out x, 1                   ; 2  (autopulls word 1 after 16 bits)
    jmp !x, zero               ; 3
    nop              [15]      ; a 1 bit: +16
zero:
    jmp y--, bit     [4]       ; 8 (0) or 24 (1) ticks high
    set pins, 0      [7]       ; stop pulse: 8 ticks low
    set pins, 1                ; 1
    set x, 31                  ; 2
gap:
    jmp x--, gap     [17]      ; 32 x 18 = 576 ticks (~40 ms) idle
.wrap
