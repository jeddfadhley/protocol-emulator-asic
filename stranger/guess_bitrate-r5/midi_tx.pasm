; MIDI OUT (UART 8N1, 31250 baud) on pin 0, engine 0.
; CLKDIV = 199: one tick = 200 clocks, one bit = 8 ticks = 1600 clocks at 50 MHz.
; Config: OUT_BASE = SET_BASE = 0, OUT_COUNT = SET_COUNT = 1, OUT_RIGHT (LSB first),
; no autopull. The first instruction sets X itself, so no X preset is needed.
.program midi_tx
    set x, 7                ; runs once after restart (line idle, high)
.wrap_target
    pull block              ; wait for a byte; this tick is the last of the stop bit
    set pins, 0      [7]    ; start bit: 8 ticks
bitloop:
    out pins, 1             ; data bit (LSB first): 1 tick ...
    jmp x--, bitloop [6]    ; ... + 7 ticks = 8 per bit
    set pins, 1      [5]    ; stop bit: 6 ticks here,
    set x, 7                ; + 1 here, + 1 for the pull (more while it stalls, line high)
.wrap
