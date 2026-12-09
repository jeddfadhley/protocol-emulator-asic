.program vga_scene
; A synthwave scene with vga_sync: a dark sky, a sun with its own colour on
; every line (stripes are lines without sun), and a ground of pink grid lines
; that scroll toward the viewer, with a dark road in the middle. The host
; only loads the stream; the chip animates the grid by itself.
;
; CLKDIV = 0 (1 tick = 1 clock, a pixel is 2). Config: out_base = 0,
; out_count = 8 (every wire, written with both syncs idle), autopull at 16.
; This engine writes every visible line's first pixel in the same clock as
; vga_sync's `out pins, 8` and wins it (engine 1 beats engine 0), so
; vga_sync's line table can be any data: its ring reads this stream.
; Host: Y = the sky (and road) colour, X = the ground colour (moved to ISR
; at the start), CRC = the grid colour. Colours are 8-wire bytes
; (vga.line_byte, both syncs idle).
;
; The stream, one record per visible line, the kind in the top 2 bits:
;   0 sky:    [0 | 14 unused]
;   1 sun:    [1 | L 6 | sun 8] [W 8 | 8 unused]: sky, the sun from pixel
;             4 + 8 (BASE + 1) + (LEFT_DELAY - 1) / 2 + 2L for 2W + 3
;             pixels, then sky again
;   2 ground: [2 | depth 14] [L 8 | W 8]: ground (or grid) colour; from
;             pixel 3 + 2L a 2-pixel grid-coloured edge, the road for 2W + 3
;             pixels, an edge, then ground (or grid) again.
;             The line is a grid line when bits of depth + TIME (GRID_LO up to
;             GRID_LO + 3) are 0: TIME moves on by 840,000 clocks a frame, so
;             the lines move; the host folds TIME's per-line steps into depth.
;   3 end of the frame, after line 479: [3 | 14 unused] [n], then n + 1
;     words dropped, so the ring reads exactly 1,024 words a frame.
.define LINE 0
.define LEFT_DELAY 1        ; set by the host (vga.scene_program): odd
.define BASE 0              ; set by the host: the sun's leftmost edge
.define GRID_HI 4           ; 16 - 4 - GRID_LO
.define GRID_LO 8

    mov isr, x                  ; ISR keeps the ground colour
next:
    out x, 2                    ; the line's kind
    jmp !x, sky
    jmp x--, k1
k1:
    jmp !x, sun
    jmp x--, k2
k2:
    jmp !x, ground
; ---- 3: end of the frame ----
    out null, 14
    out x, 16                   ; words to drop - 1
drop:
    out null, 16
    jmp x--, drop
    jmp next
; ---- 0: sky ----
sky:
    out null, 14
    wait 1 flag LINE    [31]
    nop                 [14]
    mov pins, y                 ; the line's first pixel
    jmp next
; ---- 1: sun ----
sun:
    wait 1 flag LINE    [31]
    nop                 [14]
    mov pins, y         [LEFT_DELAY]
    set x, BASE
base:
    jmp x--, base       [15]    ; 16 clocks (8 pixels) a step
    out x, 6                    ; L
left:
    jmp x--, left       [3]     ; 4 clocks (2 pixels) a step
    out pins, 8                 ; the sun's colour
    out x, 8                    ; W (from the next word)
right:
    jmp x--, right      [3]
    mov pins, y                 ; the sky again
    out null, 8
    jmp next
; ---- 2: ground ----
ground:
    out x, 14                   ; depth
    wait 1 flag LINE    [31]
    mov x, x + time
    mov osr, x
    out null, GRID_HI
    out x, 4                    ; 4 bits of depth + TIME
    out null, GRID_LO
    jmp !x, gline       [9]
    mov pins, isr               ; the ground
    out x, 8                    ; L
gl:
    jmp x--, gl         [3]
    mov pins, crc       [3]     ; road edge, 2 pixels
    mov pins, y                 ; the road
    out x, 8                    ; W
gr:
    jmp x--, gr         [3]
    mov pins, crc       [3]
    mov pins, isr
    jmp next
gline:
    mov pins, crc               ; a grid line: the whole line but the road
    out x, 8
gl2:
    jmp x--, gl2        [3]
    mov pins, crc       [3]
    mov pins, y
    out x, 8
gr2:
    jmp x--, gr2        [3]
    mov pins, crc       [3]
    mov pins, crc
    jmp next
