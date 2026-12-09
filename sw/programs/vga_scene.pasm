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
;   sky:      [000 | n - 1]: a run of n sky lines (one colour); with hills
;             [000 0 | n - 1], and [000 1 | A 8 | 4] [B 8 | colour 8] [W 8 | D 8]
;             is a hill line (scene.py: HILL_BLOCKS)
;   sun:      [01 | L 6 | sun 8] [W 8 | 8 unused]: sky, the sun from pixel
;             4 + 8 (BASE + 1) + LEFT_DELAY / 2 + 2L for 2W + 3
;             pixels, then sky again
;   ground:   [1 | K 3 | depth 12] [L 8 | W 8]: ground (or grid) colour; from
;             pixel 4 + 2L a 2-pixel grid-coloured edge, 2W + 5 pixels of
;             road, the 2-pixel centre line (when it is on), 2W + 5 pixels of
;             road, an edge, then ground (or grid) again. L = 154 - W
;             centres the road on pixel 320.
;             The line is a grid line when bits of depth + TIME (GRID_LO up to
;             GRID_LO + 3) are 0: TIME moves on by 840,000 clocks a frame, so
;             the lines move; the host folds TIME's per-line steps into depth.
;             The centre line is on when bit GRID_LO + 3 is 0, so the dashes
;             move with the grid. It is `set pins, DASHV` (R1 G1 B1 VSYNC R0;
;             the road's G0 and B0 stay). Flags DASH and GRID carry the
;             line's choice from the start of the line to its end.
;             Kerbs (lines marked ;K+ are kept only with kerbs, ;K- only
;             without; scene.py picks): a stripe just outside each road
;             edge, colour A when bit GRID_LO + 3 is 0 (with the dashes),
;             else B, so the kerbs move with the grid. The kerb's width
;             grows with the road: scene.py makes one copy of the ground
;             code per width (up to 7, each in its own page, the delays
;             KDL.. set for that width) and K picks the copy. With kerbs
;             the stream's L is the left kerb's start: L - width / 2 - 1.
;   end of the frame, after line 479: [001 | 13 unused] [n], then n + 1
;     words dropped, so the ring reads exactly 1,024 words a frame.
.define LINE 0
.define LEFT_DELAY 0        ; set by the host (vga.scene_program): even
.define BASE 0              ; set by the host: the sun's leftmost edge
.define GRID_HI 4           ; 16 - 4 - GRID_LO
.define GRID_LO 8
.define GRID_REST 11        ; GRID_LO + 3
.define DASH 5              ; flag: this line's centre line is on
.define GRID 6              ; flag: this line is a grid line
.define DASHV 27            ; set pins value for the centre line (R1 G1 VSYNC R0)
.define KDL 10              ; kerb: 2 KERB_W - 2 (left), 2 KERB_W - 4 (right)
.define KDL1 11
.define KDR 8
.define KDR1 9

    mov isr, x                  ; ISR keeps the ground colour
next:
    out x, 1                    ; 1: a ground line
    jmp !x, notg
    out x, 3                    ; K: which copy of the ground code
GROUNDS                         ; scene.py: ljmp to ground copy K (in page K + 1)
notg:
    out x, 1                    ; 1: sun
    jmp !x, se
    jmp sun
se:
    out x, 1                    ; 0: sky, 1: the end of the frame
    jmp !x, sky
; ---- the end of the frame (with hills: in another page, scene.py) ----
    ljmp endf                   ;H+
    out null, 13                ;H-
    out x, 16                   ;H- words to drop - 1
drop:                           ;H-
    out null, 16                ;H-
    jmp x--, drop               ;H-
    jmp next                    ;H-
; ---- a run of sky lines ----
sky:
    out x, 13                   ;H- lines in the run - 1
    out x, 1                    ;H+ 1: a hill line (scene.py's blocks, from `hill`)
    jmp !x, skyr                ;H+
    ljmp hill                   ;H+
skyr:                           ;H+
    out x, 12                   ;H+ lines in the run - 1
skyl:
    wait 1 flag LINE    [31]
    nop                 [14]
    mov pins, y         [LEFT_DELAY]    ; the line's first pixel
    jmp x--, skyl
    jmp next
; ---- sun ----
sun:
    wait 1 flag LINE    [31]
    nop                 [14]
    mov pins, y         [LEFT_DELAY]    ; the line's first pixel
    jmp !osre, sunrest
    jmp next
sunrest:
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
; ---- ground (scene.py copies this to the end, once per kerb width) ----
ground:
    out x, 12                   ; depth
    wait 1 flag LINE    [31]
    mov x, x + time
    mov osr, x
    out null, GRID_HI
    out x, 1                    ; bit GRID_LO + 3 of depth + TIME
    jmp !x, low                 ; 0: the dash is on, and maybe a grid line
    clr flag, DASH
    clr flag, GRID
    out null, GRID_REST
    jmp plain           [6]
low:
    set flag, DASH
    out x, 3                    ; the other 3 bits: all 0 makes a grid line
    out null, GRID_LO
    jmp !x, gline       [5]
    clr flag, GRID
plain:
    mov pins, isr       [1]     ; the ground
road:
    out x, 8            [1]     ; L
gl:
    jmp x--, gl         [3]
    skip !flag DASH     [2]     ;K+ the left kerb: A or B, written in the same clock
    jmp kla                     ;K+
    KERBB               [KDL]   ;K+
    jmp kl                      ;K+
kla:                            ;K+
    KERBA               [KDL1]  ;K+
kl:                             ;K+
    mov pins, crc       [3]     ; road edge, 2 pixels
    mov pins, y                 ; the road
    out x, 8                    ; W, half the road
    mov osr, x          [2]     ; kept for the other half
gr:
    jmp x--, gr         [3]
    skip !flag DASH
    set pins, DASHV     [3]     ; the centre line, 2 pixels
    mov pins, y
    out x, 16           [4]     ; W again
gr2:
    jmp x--, gr2        [3]
    mov pins, crc       [2]     ;K- road edge
    skip flag GRID              ;K-
    mov pins, isr               ;K- the ground again (a grid line stays)
    ljmp next                   ;K-
    mov pins, crc       [1]     ;K+ road edge
    skip !flag DASH             ;K+ the right kerb, 2 pixels after the edge
    jmp kra                     ;K+
    KERBB               [KDR]   ;K+
    jmp kr                      ;K+
kra:                            ;K+
    KERBA               [KDR1]  ;K+
kr:                             ;K+
    skip !flag GRID             ;K+ then the ground, or the grid on a grid line
    jmp krg                     ;K+
    mov pins, isr               ;K+
    ljmp next                   ;K+
krg:                            ;K+
    mov pins, crc               ;K+
    ljmp next                   ;K+
gline:
    set flag, GRID
    mov pins, crc               ; a grid line: the whole line but the road
    jmp road
