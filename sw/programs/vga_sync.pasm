.program vga_sync
; VGA 640x480 at 60 Hz: sync timing, a background colour for every line,
; and line signals for the picture engines. A 50 MHz clock gives a 25 MHz
; pixel clock (2 clocks per pixel), which every monitor accepts for this mode.
;
; CLKDIV = 15: one tick is 16 clocks = 8 pixels, and a line is 100 ticks:
;   hsync 12 | back porch 6 | visible 80 | front porch 2
; A frame is 525 lines: visible 480 | front porch 10 | vsync 2 | back porch 33
;
; Config: out_base = 0, out_count = 8 (all 8 wires of the TinyVGA PMOD:
;   R1 G1 B1 VSYNC R0 G0 B0 HSYNC), autopull at 16 bits;
;   set_base = VSYNC, set_count = 5 (VSYNC, R0, G0, B0, HSYNC) for the syncs.
; Host: Y = 0x88 (the blanking byte: both syncs idle, colour off),
;   X = 14, CRC = 478, flag 1 set, and a TX DMA ring over the whole packet RAM
;   (1,024 words, DMA0_ADDR/DMA0_COUNT) that starts at the line table:
;   240 words, two lines each (the upper byte first), then 784 words that
;   the back porch drops, so the ring starts each frame at the table again.
;
; Flags: LINE (0) and LINE2 (2) start a visible line (one per picture
; engine), ROW (1) asks for the next picture row (every 15th line), END (3)
; says the line is about to end, FRAME (4) is set in the vertical sync and
; cleared in the first visible line. X counts the 15 lines of a row.
.define HSYNC_ON 1      ; hsync pulse, vsync idle
.define IDLE 17         ; both idle (high), low colour bits off
.define VSYNC_HS 0      ; vsync pulse and hsync pulse
.define VSYNC 16        ; vsync pulse, hsync idle
.define LINE 0
.define ROW 1
.define LINE2 2
.define END 3
.define FRAME 4

    mov isr, y                  ; ISR keeps the blanking byte
.wrap_target
; ---- first visible line: also loads Y with the line count (CRC = 478) ----
    set pins, HSYNC_ON  [11]    ; tick 0: hsync
    set pins, IDLE              ; tick 12: back porch
    clr flag, END               ; tick 13
    set flag, LINE2             ; tick 14
    set flag, LINE      [2]     ; tick 15
    out pins, 8                 ; tick 18: this line's colour from the table
    jmp x--, row0               ; tick 19: count lines in this picture row
row0:
    skip !xneg                  ; X was 0: last line of the row ...
    set flag, ROW               ; ... ask for the next row
    skip !xneg
    set x, 14                   ; tick 23
    clr flag, FRAME     [30]    ; tick 24
    mov y, crc          [31]    ; tick 55
    nop                 [9]     ; tick 87
    set flag, END               ; tick 97
    mov pins, isr               ; tick 98: front porch, every colour wire off
    nop                         ; tick 99
; ---- visible lines 1-479, the same with a loop ----
visible:
    set pins, HSYNC_ON  [11]
    set pins, IDLE
    clr flag, END
    set flag, LINE2
    set flag, LINE      [2]
    out pins, 8
    jmp x--, row1
row1:
    skip !xneg
    set flag, ROW
    skip !xneg
    set x, 14           [31]
    nop                 [31]
    nop                 [9]
    set flag, END
    mov pins, isr
    jmp y--, visible
; ---- 10 lines of front porch ----
    set pins, HSYNC_ON  [11]
    set pins, IDLE      [31]
    set y, 8            [31]
    nop                 [23]
fporch:
    set pins, HSYNC_ON  [11]
    set pins, IDLE      [31]
    nop                 [31]
    jmp y--, fporch     [23]
; ---- 2 lines of vertical sync ----
    set pins, VSYNC_HS  [11]
    set pins, VSYNC     [31]
    set y, 0            [31]
    set flag, FRAME     [23]
vsync:
    set pins, VSYNC_HS  [11]
    set pins, VSYNC     [31]
    nop                 [31]
    jmp y--, vsync      [23]
; ---- 33 lines of back porch: drop the 784 words after the table ----
    set pins, HSYNC_ON  [11]
    set pins, IDLE
    set x, 15                   ; 16 words
drop0:
    out null, 16
    jmp x--, drop0
    set y, 31           [31]
    set x, 14           [21]
bporch:
    set pins, HSYNC_ON  [11]
    set pins, IDLE
    set x, 23                   ; 24 words a line, 32 lines
drop:
    out null, 16
    jmp x--, drop
    set x, 14           [31]
    jmp y--, bporch     [5]
.wrap
