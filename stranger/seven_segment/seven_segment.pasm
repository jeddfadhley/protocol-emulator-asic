; seven_segment.pasm - drive a common-anode 7-segment display (A-G + DP)
;
; Pins OUT_BASE..OUT_BASE+7 = segments A, B, C, D, E, F, G, DP.
; Common anode: a segment is lit when its pin is LOW.
; Each TX FIFO word carries one character: bit 0 = A ... bit 6 = G,
; bit 7 = DP, 1 = segment lit. The firmware shows it for 64 ticks, then
; blanks the display for at least 32 ticks (longer while it waits for the
; next word), so two equal characters in a row are still two characters.
;
; Host: OUT_BASE = 0, OUT_COUNT = 8, and PIN_OUT[7:0] = 1 (all segments
; off) before the engine starts, so enabling the drivers shows a blank.
.program seven_segment
    mov pindirs, ~null      ; drive all 8 segment pins (they are already high)
.wrap_target
    pull block              ; next character; the display stays blank meanwhile
    mov pins, ~osr  [31]    ; light the segments (active low): 32 ticks
    nop             [31]    ; + 32 ticks = character shown for 64 ticks
    mov pins, ~null [31]    ; blank (all high) for 32 ticks + the pull
.wrap
