; PJDL (PJON SoftwareBitBang) transmitter, communication mode 1.
; Engine config (handin.py): CLKDIV = 199, so one tick = 200 clocks = 4 us at 50 MHz.
;   data bit 44 us = 11 ticks, pad bit 116 us = 29 ticks, idle >= 512 us = 128 ticks.
; SET_BASE = OUT_BASE = 8 (uo_out[0]), SET_COUNT = OUT_COUNT = 1,
; OUT_RIGHT (LSB first), PULL_THRESH = 16, no autopull.
; Host words per frame: N (byte count), then the bytes packed two per word,
; low byte first (b0 | b1 << 8).

.program pjdl_tx
.wrap_target
idle_start:
    set pins, 0      [31]   ; line low (also the end of a frame's last data bit)
    set x, 2                ; 32 + 1 ticks
idle:
    jmp x--, idle    [31]   ; 3 x 32 = 96 ticks
    pull block              ; 1 tick (+ stall until the host sends a frame): count N
    out y, 16               ; 1 tick: Y = N
    jmp y--, dec            ; 1 tick: Y = N - 1 (jumps to the next word either way)
dec:
    set x, 2                ; 1 tick; idle so far >= 133 ticks = 532 us
init:                       ; frame initializer: 3 sync pads
    set pins, 1      [28]   ; pad: 29 ticks high
    set pins, 0      [9]    ; sync low: 10 ...
    jmp x--, init           ; ... + 1 = 11 ticks
byte:
    set pins, 1      [26]   ; pad: 27 ...
    pull ifempty block      ; + 1 (refills the OSR every other byte) ...
    set x, 6                ; + 1 = 29 ticks high
    set pins, 0      [10]   ; sync low: 11 ticks
bit:
    out pins, 1      [9]    ; data bits 0..6: 10 ...
    jmp x--, bit            ; ... + 1 = 11 ticks each
    out pins, 1      [9]    ; data bit 7: 10 ...
    jmp y--, byte           ; ... + 1 = 11 ticks; falls through after the last byte
.wrap
